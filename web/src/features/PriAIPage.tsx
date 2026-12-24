import { useState } from "react";
import { Bot, Send, ShieldCheck, Sparkles, User } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Principal } from "../lib/workspace";

type Props = { principal: Principal; organizationName: string; organizationId: number | null; branches: Principal["branches"]; initialBranchId: number | null };
type Message = { role: "user" | "assistant"; content: string };

const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;

const suggestions = [
  "¿Qué funciones tiene PRI y cómo puedo aprovecharlas?",
  "Explícame cómo interpretar los indicadores de inventario.",
  "¿Cómo preparo mis datos para analizarlos en PRI?",
];

export function PriAIPage({ principal, organizationName, organizationId, branches, initialBranchId }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const allowedSalesBranches = branches.filter(branch => principal.is_super_admin || ["sales.read", "inventory.read", "products.read"].some(permission => principal.permissions_by_branch[String(branch.id)]?.includes(permission)) || principal.enabled_modules_by_organization[String(branch.organization_id)]?.includes("foodtrace"));
  const initialAllowedBranch = allowedSalesBranches.some(branch => branch.id === initialBranchId) ? initialBranchId : null;
  const [selectedSalesBranchId, setSelectedSalesBranchId] = useState<number | "">(initialAllowedBranch ?? (allowedSalesBranches.length === 1 ? allowedSalesBranches[0].id : ""));

  async function send(value = prompt) {
    const question = value.trim();
    if (!question || busy) return;
    if (!supabase) { setError("La conexión de PRI no está disponible."); return; }
    const next = [...messages, { role: "user" as const, content: question }];
    setMessages(next);
    setPrompt("");
    setError("");
    setBusy(true);
    try {
      const { data: { session } } = await supabase.auth.getSession();
      if (!session?.access_token) throw new Error("Tu sesión expiró. Inicia sesión nuevamente.");
      const response = await fetch("/api/pri-ai", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.access_token}`, ...(anonKey ? { apikey: anonKey } : {}) },
        body: JSON.stringify({ messages: next.slice(-12), organizationId, branchId: selectedSalesBranchId === "" ? null : selectedSalesBranchId }),
      });
      const payload = await response.json() as { reply?: string; error?: string };
      if (!response.ok) throw new Error(payload.error || "PRI AI no pudo procesar la consulta.");
      setMessages([...next, { role: "assistant", content: payload.reply || "No se recibió una respuesta." }]);
    } catch (cause) {
      setMessages(messages);
      setError(cause instanceof Error ? cause.message : "No se pudo conectar con PRI AI.");
    } finally { setBusy(false); }
  }

  return <div className="content pri-ai-page">
    <div className="welcome-row"><div><div className="eyebrow">PRI INTELLIGENCE</div><h1>PRI AI</h1><p>Asistente inteligente para ayudarte a trabajar con PRI.</p></div><div className="pri-ai-model"><Sparkles size={15}/> Qwen · Workers AI</div></div>
    <section className="pri-ai-shell">
      <div className="pri-ai-branch-scope"><label htmlFor="pri-ai-branch">Sucursal para consultas de PRI AI y FoodTrace</label><select id="pri-ai-branch" value={selectedSalesBranchId} onChange={event => setSelectedSalesBranchId(event.target.value ? Number(event.target.value) : "")}><option value="">Seleccionar sucursal…</option>{allowedSalesBranches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></div>
      <header className="pri-ai-header"><div className="pri-ai-avatar"><Bot size={21}/></div><div><b>PRI AI · Asistente inteligente</b><small>{organizationName} · {principal.role_label}</small></div><span><i/> Sesión autenticada</span></header>
      <div className="pri-ai-messages">
        {!messages.length && <div className="pri-ai-empty"><div className="pri-ai-orb"><Sparkles size={25}/></div><h2>¿En qué puedo ayudarte?</h2><p>Consulta cómo utilizar PRI, entiende sus módulos y recibe orientación para organizar tus operaciones. No inventaré métricas ni afirmaré haber consultado datos que no he consultado.</p><div className="pri-ai-suggestions">{suggestions.map(s=><button key={s} onClick={()=>void send(s)}>{s}</button>)}</div></div>}
        {messages.map((m,i)=><div className={`pri-ai-message ${m.role}`} key={i}><span>{m.role==="assistant"?<Bot size={16}/>:<User size={16}/>}</span><p>{m.content}</p></div>)}
        {busy && <div className="pri-ai-thinking"><span/><span/><span/> PRI AI está pensando…</div>}
      </div>
      {error && <div className="error-banner pri-ai-error">{error}</div>}
      <form className="pri-ai-compose" onSubmit={e=>{e.preventDefault();void send();}}><textarea value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Escribe tu pregunta…" rows={2} maxLength={4000} disabled={busy}/><button disabled={busy||!prompt.trim()} aria-label="Enviar pregunta"><Send size={17}/></button></form>
      <div className="pri-ai-foot"><ShieldCheck size={14}/> Acceso autenticado. PRI AI no ejecuta cambios ni operaciones de escritura.</div>
    </section>
  </div>;
}
