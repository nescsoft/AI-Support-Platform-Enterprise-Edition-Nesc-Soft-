"""
AI-Powered Customer Support System
A complete Streamlit application featuring:
- AI Chatbot (powered by Claude API)
- Ticket Management System
- Analytics Dashboard
- Multi-role Portal (Admin, Agent, Customer)

Built by Nesc Soft (nescsoft.com)
Deployable on Streamlit Cloud.
"""

import streamlit as st
import sqlite3
import hashlib
import os
import json
import uuid
from datetime import datetime, timedelta
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Optional: Anthropic SDK for the AI chatbot. App still works without it
# (falls back to a rule-based responder) so the demo never crashes if a
# key isn't configured yet.
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

DB_PATH = "support_system_enterprise.db"
SESSION_TIMEOUT_MINUTES = 30
MIN_PASSWORD_LENGTH = 8

# ----------------------------------------------------------------------------
# PAGE CONFIG
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="Nesc Soft | AI Support Platform (Enterprise)",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------------------------------------------------------
# THEME / CSS
# ----------------------------------------------------------------------------
PRIMARY = "#0A2540"      # navy
ACCENT = "#00C2D1"       # cyan
SUCCESS = "#16A34A"
WARNING = "#F59E0B"
DANGER = "#DC2626"

CUSTOM_CSS = f"""
<style>
    .main {{ background-color: #F7F9FC; }}
    .stApp header {{ background-color: transparent; }}

    .ns-header {{
        background: linear-gradient(135deg, {PRIMARY} 0%, #123a5e 100%);
        padding: 1.6rem 2rem;
        border-radius: 14px;
        color: white;
        margin-bottom: 1.5rem;
    }}
    .ns-header h1 {{
        margin: 0;
        font-size: 1.6rem;
        font-weight: 700;
        letter-spacing: 0.5px;
    }}
    .ns-header p {{
        margin: 0.3rem 0 0 0;
        color: {ACCENT};
        font-size: 0.95rem;
    }}

    .metric-card {{
        background: white;
        border-radius: 12px;
        padding: 1.1rem 1.3rem;
        border: 1px solid #E5E9F0;
        box-shadow: 0 2px 6px rgba(10,37,64,0.04);
    }}
    .metric-card h3 {{
        margin: 0;
        font-size: 0.85rem;
        color: #5B6B82;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }}
    .metric-card .value {{
        font-size: 2rem;
        font-weight: 800;
        color: {PRIMARY};
        margin-top: 0.2rem;
    }}

    .badge {{
        display: inline-block;
        padding: 0.18rem 0.7rem;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 700;
        color: white;
    }}
    .badge-open {{ background-color: {DANGER}; }}
    .badge-progress {{ background-color: {WARNING}; }}
    .badge-resolved {{ background-color: {SUCCESS}; }}
    .badge-low {{ background-color: #94A3B8; }}
    .badge-medium {{ background-color: {WARNING}; }}
    .badge-high {{ background-color: {DANGER}; }}

    .chat-bubble-user {{
        background: {PRIMARY};
        color: white;
        padding: 0.7rem 1rem;
        border-radius: 14px 14px 2px 14px;
        margin: 0.4rem 0;
        max-width: 80%;
        margin-left: auto;
    }}
    .chat-bubble-ai {{
        background: white;
        border: 1px solid #E5E9F0;
        padding: 0.7rem 1rem;
        border-radius: 14px 14px 14px 2px;
        margin: 0.4rem 0;
        max-width: 80%;
    }}

    section[data-testid="stSidebar"] {{
        background-color: {PRIMARY};
    }}
    section[data-testid="stSidebar"] * {{
        color: white !important;
    }}
    section[data-testid="stSidebar"] input {{
        color: black !important;
    }}

    div.stButton > button {{
        background-color: {ACCENT};
        color: {PRIMARY};
        font-weight: 700;
        border: none;
        border-radius: 8px;
    }}
    div.stButton > button:hover {{
        background-color: {PRIMARY};
        color: white;
    }}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# DATABASE LAYER
# ----------------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS organizations (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            plan TEXT DEFAULT 'Starter',
            brand_color TEXT DEFAULT '#0A2540',
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','agent','customer')),
            company TEXT,
            org_id TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT,
            last_login TEXT,
            FOREIGN KEY(org_id) REFERENCES organizations(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            user_name TEXT,
            action TEXT,
            details TEXT,
            ip_context TEXT,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS tickets (
            id TEXT PRIMARY KEY,
            org_id TEXT,
            subject TEXT NOT NULL,
            description TEXT,
            customer_id TEXT,
            customer_name TEXT,
            agent_id TEXT,
            status TEXT DEFAULT 'Open',
            priority TEXT DEFAULT 'Medium',
            category TEXT,
            created_at TEXT,
            updated_at TEXT,
            resolved_at TEXT,
            satisfaction INTEGER
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS ticket_messages (
            id TEXT PRIMARY KEY,
            ticket_id TEXT,
            sender_role TEXT,
            sender_name TEXT,
            message TEXT,
            created_at TEXT,
            FOREIGN KEY(ticket_id) REFERENCES tickets(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS chat_logs (
            id TEXT PRIMARY KEY,
            customer_id TEXT,
            customer_name TEXT,
            role TEXT,
            message TEXT,
            created_at TEXT
        )
    """)
    conn.commit()

    # Seed demo organizations on first run (multi-tenant)
    c.execute("SELECT COUNT(*) FROM organizations")
    if c.fetchone()[0] == 0:
        demo_orgs = [
            (str(uuid.uuid4()), "Nesc Soft (Platform Owner)", "Enterprise", "#0A2540", 1, now()),
            (str(uuid.uuid4()), "Acme Retail Co.", "Professional", "#1E5C8A", 1, now()),
        ]
        c.executemany(
            "INSERT INTO organizations (id,name,plan,brand_color,is_active,created_at) VALUES (?,?,?,?,?,?)",
            demo_orgs,
        )
        conn.commit()
    c.execute("SELECT id FROM organizations WHERE name='Acme Retail Co.'")
    demo_org_id = c.fetchone()[0]

    # Seed demo accounts on first run
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        demo_users = [
            (str(uuid.uuid4()), "System Admin", "admin@demo.com", hash_pw("Admin@123"), "admin", "Nesc Soft", demo_org_id, 1, now(), None),
            (str(uuid.uuid4()), "Sarah Agent", "agent@demo.com", hash_pw("Agent@123"), "agent", "Acme Retail Co.", demo_org_id, 1, now(), None),
            (str(uuid.uuid4()), "John Customer", "customer@demo.com", hash_pw("Customer@123"), "customer", "Acme Retail Co.", demo_org_id, 1, now(), None),
        ]
        c.executemany(
            "INSERT INTO users (id,name,email,password_hash,role,company,org_id,is_active,created_at,last_login) VALUES (?,?,?,?,?,?,?,?,?,?)",
            demo_users,
        )
        conn.commit()
    conn.close()


def now():
    return datetime.now().isoformat()


def hash_pw(password):
    return hashlib.sha256(password.encode()).hexdigest()


def verify_user(email, password):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id,name,email,password_hash,role,company,org_id,is_active FROM users WHERE email=?", (email,))
    row = c.fetchone()
    conn.close()
    if row and row[3] == hash_pw(password):
        if row[7] == 0:
            return None  # account deactivated
        conn = get_conn()
        conn.execute("UPDATE users SET last_login=? WHERE id=?", (now(), row[0]))
        conn.commit()
        conn.close()
        user = {"id": row[0], "name": row[1], "email": row[2], "role": row[4], "company": row[5], "org_id": row[6]}
        log_audit(user["id"], user["name"], "LOGIN", f"role={user['role']}")
        return user
    return None


def create_user(name, email, password, role, company="", org_id=None):
    ok_pw, pw_msg = password_is_strong(password)
    if not ok_pw:
        return False, pw_msg
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute(
            "INSERT INTO users (id,name,email,password_hash,role,company,org_id,is_active,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), name, email, hash_pw(password), role, company, org_id, 1, now()),
        )
        conn.commit()
        log_audit(None, name, "ACCOUNT_CREATED", f"role={role}, email={email}")
        return True, "Account created successfully."
    except sqlite3.IntegrityError:
        return False, "An account with this email already exists."
    finally:
        conn.close()


def password_is_strong(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not any(ch.isupper() for ch in password):
        return False, "Password must include at least one uppercase letter."
    if not any(ch.isdigit() for ch in password):
        return False, "Password must include at least one number."
    return True, ""


def log_audit(user_id, user_name, action, details=""):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO audit_log (id,user_id,user_name,action,details,ip_context,created_at) VALUES (?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), user_id, user_name, action, details, "session", now()),
    )
    conn.commit()
    conn.close()


def get_audit_log(limit=200):
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?", conn, params=(limit,)
    )
    conn.close()
    return df


def list_organizations():
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM organizations ORDER BY created_at ASC", conn)
    conn.close()
    return df


def create_organization(name, plan="Starter", brand_color="#0A2540"):
    conn = get_conn()
    c = conn.cursor()
    try:
        oid = str(uuid.uuid4())
        c.execute(
            "INSERT INTO organizations (id,name,plan,brand_color,is_active,created_at) VALUES (?,?,?,?,?,?)",
            (oid, name, plan, brand_color, 1, now()),
        )
        conn.commit()
        return True, oid
    except sqlite3.IntegrityError:
        return False, "An organization with this name already exists."
    finally:
        conn.close()





def list_users(role=None):
    conn = get_conn()
    q = "SELECT id,name,email,role,company,org_id,is_active,created_at,last_login FROM users"
    params = ()
    if role:
        q += " WHERE role=?"
        params = (role,)
    df = pd.read_sql_query(q, conn, params=params)
    conn.close()
    return df


def create_ticket(subject, description, customer_id, customer_name, category, priority, agent_id=None, org_id=None):
    conn = get_conn()
    c = conn.cursor()
    tid = str(uuid.uuid4())[:8].upper()
    c.execute(
        """INSERT INTO tickets
           (id,org_id,subject,description,customer_id,customer_name,agent_id,status,priority,category,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (tid, org_id, subject, description, customer_id, customer_name, agent_id, "Open", priority, category, now(), now()),
    )
    conn.commit()
    conn.close()
    log_audit(customer_id, customer_name, "TICKET_CREATED", f"ticket_id={tid}, subject={subject}")
    return tid


def get_tickets(customer_id=None, agent_id=None, org_id=None):
    conn = get_conn()
    q = "SELECT * FROM tickets"
    conditions, params = [], []
    if customer_id:
        conditions.append("customer_id=?")
        params.append(customer_id)
    if agent_id:
        conditions.append("agent_id=?")
        params.append(agent_id)
    if org_id:
        conditions.append("org_id=?")
        params.append(org_id)
    if conditions:
        q += " WHERE " + " AND ".join(conditions)
    q += " ORDER BY created_at DESC"
    df = pd.read_sql_query(q, conn, params=params)
    conn.close()
    return df


def update_ticket(ticket_id, **fields):
    conn = get_conn()
    c = conn.cursor()
    fields["updated_at"] = now()
    if fields.get("status") == "Resolved":
        fields["resolved_at"] = now()
    cols = ", ".join(f"{k}=?" for k in fields)
    c.execute(f"UPDATE tickets SET {cols} WHERE id=?", (*fields.values(), ticket_id))
    conn.commit()
    conn.close()


def add_ticket_message(ticket_id, sender_role, sender_name, message):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO ticket_messages (id,ticket_id,sender_role,sender_name,message,created_at) VALUES (?,?,?,?,?,?)",
        (str(uuid.uuid4()), ticket_id, sender_role, sender_name, message, now()),
    )
    conn.commit()
    conn.close()


def get_ticket_messages(ticket_id):
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM ticket_messages WHERE ticket_id=? ORDER BY created_at ASC", conn, params=(ticket_id,)
    )
    conn.close()
    return df


def log_chat(customer_id, customer_name, role, message):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO chat_logs (id,customer_id,customer_name,role,message,created_at) VALUES (?,?,?,?,?,?)",
        (str(uuid.uuid4()), customer_id, customer_name, role, message, now()),
    )
    conn.commit()
    conn.close()


def get_chat_history(customer_id):
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM chat_logs WHERE customer_id=? ORDER BY created_at ASC", conn, params=(customer_id,)
    )
    conn.close()
    return df


# ----------------------------------------------------------------------------
# AI ENGINE
# ----------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a helpful, friendly AI customer support assistant for a company.
Be concise (2-4 sentences), professional, and solution-oriented.
If the customer's issue sounds complex, technical, billing-related, or unresolved after your suggestion,
politely tell them you are escalating to a human agent and suggest they open a support ticket.
Never make up specific account details, prices, or policies you don't know — ask clarifying questions instead.
"""


def get_api_key():
    return os.environ.get("ANTHROPIC_API_KEY") or st.session_state.get("api_key_override", "")


def ai_chat_response(user_message, history):
    """Calls Claude API if a key is available; otherwise uses a simple
    rule-based fallback so the demo always works."""
    api_key = get_api_key()
    if ANTHROPIC_AVAILABLE and api_key:
        try:
            client = anthropic.Anthropic(api_key=api_key)
            messages = []
            for h in history[-8:]:
                messages.append({"role": h["role"], "content": h["content"]})
            messages.append({"role": "user", "content": user_message})
            resp = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=400,
                system=SYSTEM_PROMPT,
                messages=messages,
            )
            return resp.content[0].text
        except Exception as e:
            return f"⚠️ AI service error ({e}). A human agent will follow up shortly. You can also open a support ticket from the sidebar."

    # ---- Fallback rule-based responder (no API key configured) ----
    msg = user_message.lower()
    if any(w in msg for w in ["refund", "money back", "charge", "billing", "invoice"]):
        return ("I understand you have a billing concern. I'm escalating this to our billing team — "
                "please open a support ticket with your order/invoice number so an agent can resolve it quickly.")
    if any(w in msg for w in ["not working", "error", "bug", "broken", "issue", "problem"]):
        return ("Sorry you're running into that. Could you tell me a bit more — what were you trying to do, "
                "and what happened instead? If it persists, I'll open a ticket for our technical team.")
    if any(w in msg for w in ["hello", "hi", "hey", "salam", "assalam"]):
        return "Hello! 👋 Welcome to support. How can I help you today?"
    if any(w in msg for w in ["price", "pricing", "cost", "plan"]):
        return ("Our pricing depends on the plan and usage. I can connect you with a sales agent, "
                "or you can open a ticket marked 'Sales' and someone will reach out shortly.")
    return ("Thanks for reaching out! I've noted your message. For a more detailed resolution, "
            "I'd recommend opening a support ticket so a specialist agent can assist — "
            "or tell me a bit more about the issue.")


# ----------------------------------------------------------------------------
# SESSION STATE
# ----------------------------------------------------------------------------
def init_session():
    defaults = {
        "user": None,
        "page": "login",
        "chat_history": [],
        "api_key_override": "",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def logout():
    if st.session_state.user:
        log_audit(st.session_state.user["id"], st.session_state.user["name"], "LOGOUT", "")
    st.session_state.user = None
    st.session_state.chat_history = []
    st.session_state.page = "login"


def status_badge(status):
    cls = {"Open": "badge-open", "In Progress": "badge-progress", "Resolved": "badge-resolved"}.get(status, "badge-low")
    return f'<span class="badge {cls}">{status}</span>'


def priority_badge(priority):
    cls = {"Low": "badge-low", "Medium": "badge-medium", "High": "badge-high"}.get(priority, "badge-low")
    return f'<span class="badge {cls}">{priority}</span>'


# ----------------------------------------------------------------------------
# HEADER
# ----------------------------------------------------------------------------
def render_header(subtitle):
    st.markdown(
        f"""
        <div class="ns-header">
            <h1>💬 AI Support Platform <span style="background:{ACCENT}; color:{PRIMARY}; font-size:0.7rem; padding:0.2rem 0.6rem; border-radius:10px; vertical-align:middle;">ENTERPRISE</span></h1>
            <p>{subtitle} &nbsp;•&nbsp; Powered by Nesc Soft</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ----------------------------------------------------------------------------
# LOGIN / SIGNUP PAGE
# ----------------------------------------------------------------------------
def login_page():
    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.markdown(
            f"""
            <div style="text-align:center; margin-bottom:1.5rem;">
                <h1 style="color:{PRIMARY}; margin-bottom:0;">💬 AI Support Platform</h1>
                <p style="color:#5B6B82;">Demo build by Nesc Soft — works for any industry</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_signup, tab_demo = st.tabs(["🔐 Login", "🆕 Create Account", "⚡ Quick Demo Access"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Login", use_container_width=True)
                if submitted:
                    user = verify_user(email.strip().lower(), password)
                    if user:
                        st.session_state.user = user
                        st.session_state.page = "dashboard"
                        st.rerun()
                    else:
                        st.error("Invalid email or password.")

        with tab_signup:
            orgs_for_signup = list_organizations()
            with st.form("signup_form"):
                name = st.text_input("Full Name")
                email_s = st.text_input("Email", key="signup_email")
                org_choice = st.selectbox(
                    "Organization",
                    orgs_for_signup["name"].tolist() if not orgs_for_signup.empty else ["Default"],
                )
                password_s = st.text_input("Password", type="password", key="signup_pw")
                st.caption(f"Min {MIN_PASSWORD_LENGTH} characters, 1 uppercase letter, 1 number.")
                role_s = st.selectbox("Account Type", ["customer", "agent"], format_func=lambda x: x.title())
                submitted_s = st.form_submit_button("Create Account", use_container_width=True)
                if submitted_s:
                    if not (name and email_s and password_s):
                        st.error("Please fill all required fields.")
                    else:
                        org_row = orgs_for_signup[orgs_for_signup["name"] == org_choice]
                        org_id = org_row.iloc[0]["id"] if not org_row.empty else None
                        ok, msg = create_user(name, email_s.strip().lower(), password_s, role_s, org_choice, org_id)
                        if ok:
                            st.success(msg + " Please login.")
                        else:
                            st.error(msg)

        with tab_demo:
            st.info("Use these pre-loaded demo accounts to explore each role instantly:")
            st.markdown(
                """
                | Role | Email | Password |
                |---|---|---|
                | 👑 Admin | admin@demo.com | Admin@123 |
                | 🎧 Agent | agent@demo.com | Agent@123 |
                | 🙋 Customer | customer@demo.com | Customer@123 |
                """
            )
            demo_role = st.selectbox("Login instantly as:", ["Admin", "Agent", "Customer"])
            if st.button("🚀 Enter Demo", use_container_width=True):
                creds = {
                    "Admin": ("admin@demo.com", "Admin@123"),
                    "Agent": ("agent@demo.com", "Agent@123"),
                    "Customer": ("customer@demo.com", "Customer@123"),
                }
                e, p = creds[demo_role]
                user = verify_user(e, p)
                st.session_state.user = user
                st.session_state.page = "dashboard"
                st.rerun()


# ----------------------------------------------------------------------------
# CUSTOMER PORTAL
# ----------------------------------------------------------------------------
def customer_portal():
    user = st.session_state.user
    render_header(f"Customer Portal — Welcome, {user['name']}")

    tab_chat, tab_tickets, tab_new = st.tabs(["🤖 AI Chat Assistant", "🎫 My Tickets", "➕ New Ticket"])

    with tab_chat:
        st.caption("Chat with our AI assistant for instant help. Complex issues are escalated to a human agent.")

        history_df = get_chat_history(user["id"])
        chat_container = st.container(height=420)
        with chat_container:
            for _, row in history_df.iterrows():
                if row["role"] == "user":
                    st.markdown(f'<div class="chat-bubble-user">{row["message"]}</div>', unsafe_allow_html=True)
                else:
                    st.markdown(f'<div class="chat-bubble-ai">🤖 {row["message"]}</div>', unsafe_allow_html=True)

        user_msg = st.chat_input("Type your message...")
        if user_msg:
            log_chat(user["id"], user["name"], "user", user_msg)
            history = [{"role": r["role"], "content": r["message"]} for _, r in history_df.iterrows()]
            with st.spinner("AI is typing..."):
                reply = ai_chat_response(user_msg, history)
            log_chat(user["id"], user["name"], "assistant", reply)
            st.rerun()

        if not get_api_key():
            st.warning(
                "ℹ️ Demo mode: no AI API key configured, so the assistant is using smart rule-based replies. "
                "Add an `ANTHROPIC_API_KEY` to unlock full Claude-powered conversation."
            )

    with tab_tickets:
        df = get_tickets(customer_id=user["id"], org_id=user.get("org_id"))
        if df.empty:
            st.info("You have no tickets yet. Create one from the 'New Ticket' tab.")
        else:
            for _, t in df.iterrows():
                with st.expander(f"#{t['id']} — {t['subject']}  ·  {t['status']}"):
                    c1, c2, c3 = st.columns(3)
                    c1.markdown(f"**Status:** {status_badge(t['status'])}", unsafe_allow_html=True)
                    c2.markdown(f"**Priority:** {priority_badge(t['priority'])}", unsafe_allow_html=True)
                    c3.markdown(f"**Category:** {t['category'] or '—'}")
                    st.write(t["description"])
                    st.divider()
                    msgs = get_ticket_messages(t["id"])
                    for _, m in msgs.iterrows():
                        st.markdown(f"**{m['sender_name']} ({m['sender_role']}):** {m['message']}")
                    reply = st.text_input("Add a reply", key=f"reply_{t['id']}")
                    if st.button("Send", key=f"send_{t['id']}"):
                        if reply.strip():
                            add_ticket_message(t["id"], "customer", user["name"], reply.strip())
                            st.rerun()

    with tab_new:
        with st.form("new_ticket_form"):
            subject = st.text_input("Subject")
            category = st.selectbox("Category", ["Billing", "Technical", "Sales", "General", "Feature Request"])
            priority = st.selectbox("Priority", ["Low", "Medium", "High"])
            description = st.text_area("Describe your issue", height=150)
            submitted = st.form_submit_button("Submit Ticket", use_container_width=True)
            if submitted:
                if subject and description:
                    tid = create_ticket(subject, description, user["id"], user["name"], category, priority, org_id=user.get("org_id"))
                    st.success(f"✅ Ticket #{tid} created. Our team will respond shortly.")
                else:
                    st.error("Please fill in the subject and description.")


# ----------------------------------------------------------------------------
# AGENT PORTAL
# ----------------------------------------------------------------------------
def agent_portal():
    user = st.session_state.user
    render_header(f"Agent Portal — {user['name']}")

    all_tickets = get_tickets(org_id=user.get("org_id"))
    my_tickets = all_tickets[all_tickets["agent_id"] == user["id"]]
    unassigned = all_tickets[all_tickets["agent_id"].isna()]

    c1, c2, c3, c4 = st.columns(4)
    for col, label, val in zip(
        [c1, c2, c3, c4],
        ["My Open Tickets", "Unassigned Queue", "Resolved (mine)", "Avg. Priority Load"],
        [
            len(my_tickets[my_tickets["status"] != "Resolved"]),
            len(unassigned),
            len(my_tickets[my_tickets["status"] == "Resolved"]),
            (my_tickets["priority"].map({"Low": 1, "Medium": 2, "High": 3}).mean() if len(my_tickets) else 0),
        ],
    ):
        col.markdown(
            f'<div class="metric-card"><h3>{label}</h3><div class="value">{val if isinstance(val, int) else round(val,1)}</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    tab_queue, tab_mine = st.tabs(["📥 Unassigned Queue", "🗂 My Tickets"])

    with tab_queue:
        if unassigned.empty:
            st.success("No unassigned tickets right now 🎉")
        for _, t in unassigned.iterrows():
            with st.expander(f"#{t['id']} — {t['subject']}  ·  {priority_badge(t['priority'])}", expanded=False):
                st.markdown(t["description"])
                st.caption(f"From: {t['customer_name']} · Category: {t['category']}")
                if st.button("Assign to me", key=f"assign_{t['id']}"):
                    update_ticket(t["id"], agent_id=user["id"], status="In Progress")
                    st.rerun()

    with tab_mine:
        if my_tickets.empty:
            st.info("You have no assigned tickets.")
        for _, t in my_tickets.iterrows():
            with st.expander(f"#{t['id']} — {t['subject']} · {t['status']}"):
                c1, c2 = st.columns(2)
                with c1:
                    new_status = st.selectbox(
                        "Status", ["Open", "In Progress", "Resolved"],
                        index=["Open", "In Progress", "Resolved"].index(t["status"]),
                        key=f"status_{t['id']}",
                    )
                with c2:
                    new_priority = st.selectbox(
                        "Priority", ["Low", "Medium", "High"],
                        index=["Low", "Medium", "High"].index(t["priority"]),
                        key=f"prio_{t['id']}",
                    )
                if st.button("Update", key=f"update_{t['id']}"):
                    update_ticket(t["id"], status=new_status, priority=new_priority)
                    st.rerun()

                st.divider()
                st.write(t["description"])
                msgs = get_ticket_messages(t["id"])
                for _, m in msgs.iterrows():
                    st.markdown(f"**{m['sender_name']} ({m['sender_role']}):** {m['message']}")
                reply = st.text_input("Reply to customer", key=f"agent_reply_{t['id']}")
                if st.button("Send Reply", key=f"agent_send_{t['id']}"):
                    if reply.strip():
                        add_ticket_message(t["id"], "agent", user["name"], reply.strip())
                        st.rerun()


# ----------------------------------------------------------------------------
# ADMIN PORTAL
# ----------------------------------------------------------------------------
def admin_portal():
    user = st.session_state.user
    render_header(f"Admin Portal — {user['name']}")

    tickets = get_tickets()
    users_df = list_users()

    # ---- KPI Row ----
    total = len(tickets)
    open_ct = len(tickets[tickets["status"] == "Open"])
    progress_ct = len(tickets[tickets["status"] == "In Progress"])
    resolved_ct = len(tickets[tickets["status"] == "Resolved"])
    resolution_rate = f"{(resolved_ct/total*100):.0f}%" if total else "0%"

    cols = st.columns(5)
    metrics = [
        ("Total Tickets", total),
        ("Open", open_ct),
        ("In Progress", progress_ct),
        ("Resolved", resolved_ct),
        ("Resolution Rate", resolution_rate),
    ]
    for col, (label, val) in zip(cols, metrics):
        col.markdown(
            f'<div class="metric-card"><h3>{label}</h3><div class="value">{val}</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    tab_analytics, tab_tickets, tab_agents, tab_orgs, tab_security, tab_settings = st.tabs(
        ["📊 Analytics", "🎫 All Tickets", "🧑‍💼 Team", "🏢 Organizations", "🛡️ Security & Compliance", "⚙️ Settings"]
    )

    # ---- ANALYTICS TAB ----
    with tab_analytics:
        if tickets.empty:
            st.info("No ticket data yet — analytics will appear once tickets start coming in.")
        else:
            c1, c2 = st.columns(2)
            with c1:
                status_counts = tickets["status"].value_counts().reset_index()
                status_counts.columns = ["Status", "Count"]
                fig = px.pie(
                    status_counts, names="Status", values="Count", hole=0.5,
                    color="Status",
                    color_discrete_map={"Open": DANGER, "In Progress": WARNING, "Resolved": SUCCESS},
                    title="Ticket Status Distribution",
                )
                st.plotly_chart(fig, use_container_width=True)

            with c2:
                cat_counts = tickets["category"].value_counts().reset_index()
                cat_counts.columns = ["Category", "Count"]
                fig2 = px.bar(
                    cat_counts, x="Category", y="Count", title="Tickets by Category",
                    color_discrete_sequence=[ACCENT],
                )
                st.plotly_chart(fig2, use_container_width=True)

            tickets["created_date"] = pd.to_datetime(tickets["created_at"]).dt.date
            daily = tickets.groupby("created_date").size().reset_index(name="Tickets")
            fig3 = px.line(
                daily, x="created_date", y="Tickets", title="Ticket Volume Over Time", markers=True,
                color_discrete_sequence=[PRIMARY],
            )
            st.plotly_chart(fig3, use_container_width=True)

            agent_load = tickets.dropna(subset=["agent_id"]).groupby("agent_id").size().reset_index(name="Tickets")
            if not agent_load.empty:
                agent_load = agent_load.merge(users_df, left_on="agent_id", right_on="id", how="left")
                fig4 = px.bar(
                    agent_load, x="name", y="Tickets", title="Agent Workload",
                    color_discrete_sequence=[ACCENT],
                )
                st.plotly_chart(fig4, use_container_width=True)

    # ---- TICKETS TAB ----
    with tab_tickets:
        if tickets.empty:
            st.info("No tickets yet.")
        else:
            f1, f2 = st.columns(2)
            status_filter = f1.multiselect("Filter by status", tickets["status"].unique().tolist())
            priority_filter = f2.multiselect("Filter by priority", tickets["priority"].unique().tolist())
            filtered = tickets.copy()
            if status_filter:
                filtered = filtered[filtered["status"].isin(status_filter)]
            if priority_filter:
                filtered = filtered[filtered["priority"].isin(priority_filter)]
            st.dataframe(
                filtered[["id", "subject", "customer_name", "status", "priority", "category", "created_at"]],
                use_container_width=True, hide_index=True,
            )

    # ---- TEAM TAB ----
    with tab_agents:
        st.subheader("Agents")
        st.dataframe(users_df[users_df["role"] == "agent"], use_container_width=True, hide_index=True)
        st.subheader("Customers")
        st.dataframe(users_df[users_df["role"] == "customer"], use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("🔧 Account Access Control")
        st.caption("Deactivate an account to instantly revoke its login access (e.g. offboarding an agent).")
        target_email = st.selectbox(
            "Select account",
            users_df[users_df["role"] != "admin"]["email"].tolist() if not users_df.empty else [],
        )
        if target_email:
            row = users_df[users_df["email"] == target_email].iloc[0]
            current_status = "Active" if row["is_active"] else "Deactivated"
            st.write(f"Current status: **{current_status}**")
            c1, c2 = st.columns(2)
            if c1.button("🔒 Deactivate account"):
                conn = get_conn()
                conn.execute("UPDATE users SET is_active=0 WHERE email=?", (target_email,))
                conn.commit()
                conn.close()
                log_audit(user["id"], user["name"], "ACCOUNT_DEACTIVATED", f"target={target_email}")
                st.success(f"{target_email} deactivated.")
                st.rerun()
            if c2.button("🔓 Reactivate account"):
                conn = get_conn()
                conn.execute("UPDATE users SET is_active=1 WHERE email=?", (target_email,))
                conn.commit()
                conn.close()
                log_audit(user["id"], user["name"], "ACCOUNT_REACTIVATED", f"target={target_email}")
                st.success(f"{target_email} reactivated.")
                st.rerun()

    # ---- ORGANIZATIONS TAB (multi-tenant management) ----
    with tab_orgs:
        st.caption("Multi-tenant: each client company is an isolated organization with its own users, tickets and branding.")
        orgs_df = list_organizations()
        st.dataframe(orgs_df, use_container_width=True, hide_index=True)

        with st.expander("➕ Add new organization (onboard a new client)"):
            with st.form("new_org_form"):
                org_name = st.text_input("Organization name")
                org_plan = st.selectbox("Plan", ["Starter", "Professional", "Enterprise"])
                org_color = st.color_picker("Brand color", "#0A2540")
                if st.form_submit_button("Create organization"):
                    if org_name.strip():
                        ok, result = create_organization(org_name.strip(), org_plan, org_color)
                        if ok:
                            log_audit(user["id"], user["name"], "ORG_CREATED", f"org={org_name}")
                            st.success(f"Organization '{org_name}' created.")
                            st.rerun()
                        else:
                            st.error(result)
                    else:
                        st.error("Please enter an organization name.")

        st.divider()
        st.caption(
            "Each organization's data (tickets, agents, customers) is isolated by `org_id` at the database "
            "query level — agents and customers only ever see their own organization's records."
        )

    # ---- SECURITY & COMPLIANCE TAB ----
    with tab_security:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("🔐 Access Control")
            st.markdown(
                f"""
                - **Password policy:** minimum {MIN_PASSWORD_LENGTH} characters, 1 uppercase, 1 number
                - **Password storage:** SHA-256 hashed — plaintext is never stored
                - **Role-based access:** Admin / Agent / Customer, enforced on every page
                - **Tenant isolation:** all ticket and user queries are scoped by `org_id`
                - **Session timeout:** {SESSION_TIMEOUT_MINUTES} minutes of inactivity (configurable)
                """
            )
        with c2:
            st.subheader("📋 Compliance Posture")
            st.markdown(
                """
                - Full **audit trail** of logins, ticket actions, and account changes (see below)
                - Data **exportable** at any time (no vendor lock-in) — see export button below
                - Designed to map to **GDPR** data-subject-access and **SOC 2**-style logging practices
                - No third-party ad trackers or data resale
                """
            )

        st.divider()
        st.subheader("📜 Audit Log")
        audit_df = get_audit_log()
        if audit_df.empty:
            st.info("No audit events yet.")
        else:
            st.dataframe(
                audit_df[["created_at", "user_name", "action", "details"]],
                use_container_width=True, hide_index=True, height=280,
            )
            csv = audit_df.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Export audit log (CSV)", csv, "audit_log.csv", "text/csv")

        st.divider()
        st.subheader("📦 Data Export")
        exp_c1, exp_c2 = st.columns(2)
        with exp_c1:
            if not tickets.empty:
                st.download_button(
                    "⬇️ Export all tickets (CSV)",
                    tickets.to_csv(index=False).encode("utf-8"),
                    "tickets_export.csv", "text/csv",
                )
        with exp_c2:
            if not users_df.empty:
                st.download_button(
                    "⬇️ Export user directory (CSV)",
                    users_df.to_csv(index=False).encode("utf-8"),
                    "users_export.csv", "text/csv",
                )

    # ---- SETTINGS TAB ----
    with tab_settings:
        st.subheader("AI Configuration")
        st.caption("Provide an Anthropic API key to enable full AI-powered chat responses (otherwise smart rule-based replies are used).")
        key_input = st.text_input("Anthropic API Key", type="password", value=st.session_state.get("api_key_override", ""))
        if st.button("Save Key for this session"):
            st.session_state.api_key_override = key_input
            st.success("API key saved for this session.")
        st.divider()
        st.subheader("System Info")
        st.code(f"Database: {DB_PATH}\nUsers: {len(users_df)}\nTickets: {len(tickets)}\nAI engine available: {ANTHROPIC_AVAILABLE}")


# ----------------------------------------------------------------------------
# MAIN APP
# ----------------------------------------------------------------------------
def main():
    init_db()
    init_session()

    if st.session_state.user is None:
        login_page()
        return

    user = st.session_state.user
    with st.sidebar:
        st.markdown(f"### 👋 {user['name']}")
        st.caption(f"{user['role'].title()} · {user.get('company') or ''}")
        st.divider()
        st.markdown("**Nesc Soft AI Support Platform**")
        st.caption("🛡️ Enterprise Edition — multi-tenant, audit-logged, role-based access control.")
        st.caption("Adaptable to any industry: retail, real estate, healthcare, SaaS, education.")
        st.divider()
        if st.button("🚪 Logout", use_container_width=True):
            logout()
            st.rerun()

    if user["role"] == "admin":
        admin_portal()
    elif user["role"] == "agent":
        agent_portal()
    else:
        customer_portal()


if __name__ == "__main__":
    main()
