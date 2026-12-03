# Frontend

React patient portal for the authenticated Member 1 backend. See the root README and docs/SHOWCASE.md.

`npm.cmd ci` and `npm.cmd run build` produce the UI served by the backend launcher. For Vite development, run the backend on port 8000 and `npm.cmd run dev`; `/api` and `/demo` are proxied to that backend.

All active UI requests go through `/api/v1`, with the patient's bearer token kept in sessionStorage. No patient ID is hard-coded. The unused earlier UI components are retained for reference; the active entry point is src/App.jsx.
