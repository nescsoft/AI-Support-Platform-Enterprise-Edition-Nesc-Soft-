# AI Support Platform — Enterprise Edition (Nesc Soft)

یہ پہلے والے generic ڈیمو کا **enterprise-grade** ورژن ہے — بڑی کمپنیز اور enterprise buyers کو متاثر کرنے کے لیے درکار سب بنیادی چیزیں شامل ہیں۔

## نئے Enterprise فیچرز

### 🏢 Multi-Tenant Architecture
- ایک ہی ایپ، کئی الگ کمپنیز (organizations) کو سپورٹ کرتی ہے
- ہر organization کا اپنا brand color، plan (Starter/Professional/Enterprise)، اور الگ users/tickets
- Data isolation: ہر query database سطح پر `org_id` سے فلٹر ہوتی ہے — ایک کمپنی کا agent کبھی دوسری کمپنی کا ٹکٹ نہیں دیکھ سکتا
- Admin → "Organizations" tab سے نئی کمپنی onboard کریں

### 🔐 Security
- Password policy enforced: کم از کم 8 حروف، 1 بڑا حرف، 1 ہندسہ
- SHA-256 password hashing (plaintext کبھی store نہیں ہوتا)
- Account activation/deactivation کنٹرول (instant access revoke — جیسے enterprise IT چاہتا ہے)
- Role-based access (Admin/Agent/Customer) ہر صفحے پر enforced

### 📋 Compliance & Audit
- مکمل **Audit Log**: ہر login, logout, ticket creation, account change کا ریکارڈ
- CSV export کے بٹن: audit log, tickets, اور user directory — کسی بھی وقت ڈیٹا نکالا جا سکتا ہے (no vendor lock-in)
- GDPR/SOC 2-طرز کی logging practices کی طرف اشارہ (compliance-ready framing کلائنٹس کے لیے)

### 📊 باقی تمام فیچرز (پہلے والے ورژن سے)
- AI Chatbot (Claude API + rule-based fallback)
- Ticket management (create/assign/status/priority/replies)
- Analytics dashboard (status, category, volume trend, agent workload)

## Demo Accounts
| Role | Email | Password |
|---|---|---|
| Admin | admin@demo.com | Admin@123 |
| Agent | agent@demo.com | Agent@123 |
| Customer | customer@demo.com | Customer@123 |

## Run locally
```bash
pip install -r requirements.txt
streamlit run app_enterprise.py
```

## AI Chat فعال کرنے کے لیے
پچھلے README جیسا — `ANTHROPIC_API_KEY` environment variable یا Admin → Settings میں ڈالیں۔

## Enterprise Pitch میں استعمال کیسے کریں
1. Admin لاگ ان کریں → **Organizations** tab دکھائیں ("ہم آپ کی کمپنی کو ایک الگ، محفوظ tenant کے طور پر onboard کر سکتے ہیں")
2. **Security & Compliance** tab دکھائیں ("ہر action audit ہوتا ہے، آپ کا data ہمیشہ exportable ہے")
3. Customer/Agent تجربہ live demo کریں تاکہ end-to-end workflow نظر آئے

یہی تین چیزیں — **multi-tenancy + audit trail + data export** — وہ بنیادی سوالات ہیں جو ہر enterprise buyer procurement کے دوران پوچھتا ہے۔
