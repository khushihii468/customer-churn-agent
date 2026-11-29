# RetailIQ web dashboard

The React dashboard shows historical UCI Online Retail II churn scores from FastAPI. Choose a scoring date, page through the ranked customers, and open a customer to inspect the seven behavior features and signed SHAP score points.

Start the Compose app on port 3000. For a Vite development server that uses that API, run from this directory. [Docker quick start](../../README.md#run-locally)

```bash
npm ci
VITE_API_BASE_URL=http://127.0.0.1:3000/api/v1 npm run dev -- --host 127.0.0.1 --strictPort
```

Open [the development dashboard](http://127.0.0.1:5173/). The usual tests and production build run from the repository root. [Testing commands](../../README.md#testing-and-deployment)
