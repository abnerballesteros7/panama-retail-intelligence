import { lazy, Suspense } from "react";
import { DemoCenter } from "./features/DemoCenter";

const AuthenticatedApp = lazy(() => import("./AuthenticatedApp"));

function App() {
  const publicDemo = new URLSearchParams(window.location.search).get("demo") === "1";
  if (publicDemo) return <DemoCenter />;
  return <Suspense fallback={<main className="login-loading">Cargando PRI…</main>}><AuthenticatedApp /></Suspense>;
}

export default App;
