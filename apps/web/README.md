# RetailIQ web dashboard

The React dashboard shows historical UCI Online Retail II churn scores from FastAPI. Choose a scoring date, page through the ranked customers, and open a customer to inspect the seven behavior features and signed SHAP score points.

Follow the [local runbook](../../docs/runbooks/local-churn-dashboard.md) to start PostgreSQL and FastAPI. Then run:

```bash
npm ci
npm run dev -- --host 127.0.0.1 --strictPort
npm test
npm run build
```

The Vite development server forwards `/api` to FastAPI at `http://127.0.0.1:8000`. A build can set `VITE_API_BASE_URL` when it needs to reach the API at a separate origin.
