import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Bot, RefreshCw, Send, ShieldCheck, Sparkles, User, ChevronDown, Building2, KeyRound, Minus, Plus, MessageSquarePlus, Mic, MicOff, Volume2, VolumeX } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Principal } from "../lib/workspace";

type Props = { principal: Principal; organizationName: string; organizationId: number | null; branches: Principal["branches"]; initialBranchId: number | null };
type Message = { role: "user" | "assistant"; content: string; diagnostics?: string };
type SpeechResult = { isFinal: boolean; 0: { transcript: string } };
type SpeechEvent = { resultIndex: number; results: ArrayLike<SpeechResult> };
type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean;
  onresult: ((event: SpeechEvent) => void) | null;
  onerror: (() => void) | null; onend: (() => void) | null;
  start(): void; stop(): void;
};
type SpeechWindow = Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;
function formatChatText(content: string): ReactNode {
  const normalized = content.replace(/\\\r?\n/g, "\n").replace(/&#x20;/gi, " ").replace(/\\([#>*_-])/g, "$1").replace(/(\d+)\\\./g, "$1.");
  const inline = (value: string, prefix: string) => value.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).filter(Boolean).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={prefix + index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("*") && part.endsWith("*")) return <em key={prefix + index}>{part.slice(1, -1)}</em>;
    return <span key={prefix + index}>{part}</span>;
  });
  const blocks: ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  let paragraph: string[] = [];
  const flushList = () => {
    if (!list) return;
    const List = list.ordered ? "ol" : "ul";
    blocks.push(<List className="pri-ai-rich-list" key={"list-" + blocks.length}>{list.items.map((item, i) => <li key={i}>{inline(item, "li-" + i + "-")}</li>)}</List>);
    list = null;
  };
  const flushParagraph = () => {
    if (!paragraph.length) return;
    blocks.push(<p className="pri-ai-rich-paragraph" key={"p-" + blocks.length}>{paragraph.map((line, i) => <span key={i}>{i > 0 ? " " : ""}{inline(line, "p-" + blocks.length + "-" + i)}</span>)}</p>);
    paragraph = [];
  };
  for (const rawLine of normalized.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) { flushParagraph(); flushList(); continue; }
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    const unordered = line.match(/^[-*]\s+(.+)$/);
    const ordered = line.match(/^\d+[.)]\s+(.+)$/);
    if (heading) {
      flushParagraph(); flushList();
      const Heading = heading[1].length === 1 ? "h3" : "h4";
      blocks.push(<Heading className="pri-ai-rich-heading" key={"h-" + blocks.length}>{inline(heading[2], "h-" + blocks.length + "-")}</Heading>);
    } else if (unordered || ordered) {
      flushParagraph();
      const isOrdered = Boolean(ordered);
      if (list && list.ordered !== isOrdered) flushList();
      if (!list) list = { ordered: isOrdered, items: [] };
      list.items.push((unordered ?? ordered)![1]);
    } else if (/^---+$/.test(line)) {
      flushParagraph(); flushList();
      blocks.push(<hr className="pri-ai-rich-divider" key={"hr-" + blocks.length}/>);
    } else {
      flushList();
      paragraph.push(line.replace(/^>\s?/, ""));
    }
  }
  flushParagraph(); flushList();
  return <>{blocks}</>;
}

const suggestions = [
  { label: "Mis accesos", prompt: "¿A qué organizaciones y sucursales tengo acceso?" },
  { label: "Ventas", prompt: "¿Qué información de ventas puedes consultar?" },
  { label: "Ayuda", prompt: "¿Cómo puedes ayudarme dentro de PRI?" },
];

export function PriAIPage({ principal, organizationName, organizationId, branches, initialBranchId }: Props) {
  const storageKey = useMemo(() => "pri-ai-chat:" + principal.user_id, [principal.user_id]);
  const [messages, setMessages] = useState<Message[]>(() => {
    try {
      const saved = window.sessionStorage.getItem(storageKey);
      const parsed = saved ? JSON.parse(saved) as Message[] : [];
      return Array.isArray(parsed) ? parsed.filter(item => item && (item.role === "user" || item.role === "assistant") && typeof item.content === "string").slice(-24) : [];
    } catch { return []; }
  });
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const recognitionRef = useRef<Recognition | null>(null);
  const [error, setError] = useState("");
  const [scopeOpen, setScopeOpen] = useState(false);
  const [fontSize, setFontSize] = useState(12);
  useEffect(() => () => {
    recognitionRef.current?.stop();
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }, []);
  const selectableOrganizations = principal.organizations.filter(org => principal.enabled_modules_by_organization[String(org.id)]?.includes("pri_intelligence"));
  const defaultOrganizationId = organizationId ?? (selectableOrganizations.length === 1 ? selectableOrganizations[0].id : "");
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<number | "">(defaultOrganizationId);
  const activeOrganizationId = selectedOrganizationId === "" ? null : selectedOrganizationId;
  const allowedBranches = branches.filter(branch => branch.organization_id === activeOrganizationId && (principal.is_super_admin ||
    ["sales.read", "inventory.read", "products.read"].some(permission => principal.permissions_by_branch[String(branch.id)]?.includes(permission)) ||
    (principal.enabled_modules_by_organization[String(branch.organization_id)]?.includes("foodtrace") && principal.permissions_by_branch[String(branch.id)]?.includes("inventory.read"))));
  const initialAllowedBranch = allowedBranches.some(branch => branch.id === initialBranchId) ? initialBranchId : null;
  const [selectedBranchId, setSelectedBranchId] = useState<number | "">(initialAllowedBranch ?? (allowedBranches.length === 1 ? allowedBranches[0].id : ""));
  useEffect(() => {
    setSelectedOrganizationId(defaultOrganizationId);
  }, [organizationId, defaultOrganizationId]);
  useEffect(() => {
    const nextBranch = allowedBranches.some(branch => branch.id === initialBranchId) ? (initialBranchId ?? "") : allowedBranches.length === 1 ? allowedBranches[0].id : "";
    setSelectedBranchId(nextBranch);
  }, [activeOrganizationId, initialBranchId, branches]);

  useEffect(() => {
    try { window.sessionStorage.setItem(storageKey, JSON.stringify(messages.slice(-24))); }
    catch { /* Chat remains usable if session storage is unavailable. */ }
  }, [messages, storageKey]);

  const permissionCount = useMemo(() => new Set([...Object.values(principal.permissions_by_branch).flat(), ...Object.values(principal.permissions_by_organization).flat()]).size, [principal.permissions_by_branch, principal.permissions_by_organization]);

  function toggleListening() {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const speechWindow = window as SpeechWindow;
    const RecognitionConstructor = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition;
    if (!RecognitionConstructor) { setError("El reconocimiento de voz no está disponible en este navegador. Puedes escribir tu pregunta."); return; }
    setError("");
    const recognition = new RecognitionConstructor();
    recognition.lang = "es-PA";
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.onresult = event => {
      let transcript = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) transcript += event.results[i][0].transcript;
      }
      if (transcript.trim()) setPrompt(current => (current ? current + " " : "") + transcript.trim());
    };
    recognition.onerror = () => { setListening(false); setError("No se pudo capturar el audio. Comprueba el permiso del micrófono e inténtalo otra vez."); };
    recognition.onend = () => setListening(false);
    recognitionRef.current = recognition;
    try { recognition.start(); setListening(true); }
    catch { setListening(false); setError("No se pudo iniciar el micrófono. Inténtalo nuevamente."); }
  }

  function speak(text: string) {
    if (!("speechSynthesis" in window)) { setError("La lectura en voz alta no está disponible en este navegador."); return; }
    if (speaking) { window.speechSynthesis.cancel(); setSpeaking(false); return; }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "es-PA";
    utterance.rate = 1;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  }

  async function send(value = prompt) {
    const question = value.trim();
    if (!question || busy) return;
    const next: Message[] = [...messages, { role: "user" as const, content: question }].slice(-24);
    setMessages(next); setPrompt(""); setError("");

    const accessIntent = /\b(mis accesos|mis sucursales|mis permisos|mi perfil de acceso|mi rol|mi organizaci[oó]n|a d[oó]nde tengo acceso|a qu[eé] (?:organizaciones|empresas|sucursales)|qu[eé] (?:organizaciones|empresas|sucursales|permisos|accesos|rol) (?:tengo|tiene|me corresponden|est[aá]n asignad[oa]s)|sucursales (?:tengo|puedo) acceso)\b/i.test(question);
    if (accessIntent) {
      const accessLines = principal.organizations.map(org => {
        const role = principal.organization_roles.find(item => item.organization_id === org.id);
        const orgBranches = principal.branches.filter(branch => branch.organization_id === org.id);
        const branchLines = orgBranches.length
          ? orgBranches.map(branch => {
              const permissions = principal.permissions_by_branch[String(branch.id)] ?? [];
              return `  - **${branch.name}** — ${principal.is_super_admin ? "Acceso global (Super Admin)" : permissions.length ? permissions.join(", ") : "Acceso visible en la sesión; permisos de módulo sujetos a autorización del servidor"}`;
            }).join("\n")
          : "  - Sin sucursales asignadas.";
        const orgPermissions = principal.permissions_by_organization[String(org.id)] ?? [];
        return [
          `**${org.name}**`,
          principal.is_super_admin ? "Rol: Super Admin" : role ? `Rol: ${role.role_name}` : "",
          !principal.is_super_admin && orgPermissions.length ? `Permisos organizacionales: ${orgPermissions.join(", ")}` : "",
          "**Sucursales:**",
          branchLines
        ].filter(Boolean).join("\n");
      });
      const accessReply = [
        "**Este es el alcance que figura en tu sesión actual de PRI:**",
        `Organizaciones: **${principal.organizations.length}** · Sucursales visibles: **${principal.branches.length}**`,
        accessLines.length ? accessLines.join("\n\n") : "No hay organizaciones visibles en la sesión.",
        principal.is_super_admin ? "Tu sesión tiene perfil Super Admin." : "La disponibilidad final de cada operación también se valida en el servidor según sus permisos y el módulo correspondiente.",
        "Información tomada del perfil autenticado; no se modificó ningún dato."
      ].join("\n\n");
      const answer: Message = { role: "assistant", content: accessReply, diagnostics: "Perfil de acceso de la sesión PRI" };
      setMessages([...next, answer].slice(-24));
      return;
    }

    if (!supabase) { setError("La conexión de PRI no está disponible."); return; }
    if (!activeOrganizationId) { setError("Selecciona una organización con PRI Intelligence habilitado para continuar."); return; }
    setBusy(true);
    try {
      const { data: { session } } = await supabase.auth.getSession();
      if (!session?.access_token) throw new Error("Tu sesión expiró. Inicia sesión nuevamente.");
      const response = await fetch("/api/pri-ai", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token, ...(anonKey ? { apikey: anonKey } : {}) },
        body: JSON.stringify({ messages: next.slice(-12), organizationId: activeOrganizationId, branchId: selectedBranchId === "" ? null : selectedBranchId }),
      });
      const payload = await response.json() as { reply?: string; error?: string; model?: string };
      if (!response.ok) throw new Error(payload.error || "PRI AI no pudo procesar la consulta.");
      const reply = payload.reply || "No se recibió una respuesta.";
      const answer: Message = { role: "assistant", content: reply, ...(payload.model ? { diagnostics: "Generada con " + payload.model } : {}) };
      setMessages([...next, answer].slice(-24));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo conectar con PRI AI.");
    } finally { setBusy(false); }
  }

  function startNewChat() {
    if (busy) return;
    setMessages([]);
    setPrompt("");
    setError("");
  }

  const roleLabel = principal.is_super_admin ? "SUPER ADMIN" : principal.role_label.toUpperCase();
  const selectedBranch = allowedBranches.find(branch => branch.id === selectedBranchId);
  const selectedOrganization = principal.organizations.find(org => org.id === activeOrganizationId);
  return <div className="content pri-ai-page">
    <div className="pri-ai-page-heading">
      <div className="eyebrow">PRI AI / INTELIGENCIA ASISTIDA</div>
      <h1>Tu asistente PRI</h1>
      <p>Un asistente central que respeta tu identidad, organización, sucursales y permisos dentro de Panama Retail Intelligence.</p>
    </div>
    <div className="pri-ai-context">
      <div className="pri-ai-greeting">
        <div><b>Hola, {principal.full_name || "Usuario PRI"}</b><small>Sesión verificada · {roleLabel}</small></div>
        <button type="button" className="pri-ai-refresh" onClick={() => window.location.reload()}><RefreshCw size={14}/> Actualizar permisos</button>
      </div>
      <div className="pri-ai-metrics">
        <div><span>Organizaciones</span><b>{principal.organizations.length}</b></div>
        <div><span>Sucursales accesibles</span><b>{principal.branches.length}</b></div>
        <div><span>{principal.is_super_admin ? "Alcance" : "Permisos disponibles"}</span><b>{principal.is_super_admin ? "Global" : permissionCount}</b></div>
      </div>
      <button type="button" className="pri-ai-scope-toggle" onClick={() => setScopeOpen(value => !value)} aria-expanded={scopeOpen}>
        <span><KeyRound size={15}/> Ver mi alcance y permisos</span><ChevronDown size={16} className={scopeOpen ? "rotated" : ""}/>
      </button>
      {scopeOpen && <div className="pri-ai-scope-details">
        {principal.organizations.map(org => {
          const orgRole = principal.organization_roles.find(role => role.organization_id === org.id);
          const orgBranches = principal.branches.filter(branch => branch.organization_id === org.id);
          return <div className="pri-ai-scope-org" key={org.id}>
            <b><Building2 size={14}/>{org.name}</b>
            {!principal.is_super_admin && orgRole && <small>Rol organizacional: {orgRole.role_name}</small>}
            {!principal.is_super_admin && (principal.permissions_by_organization[String(org.id)]?.length ?? 0) > 0 && <small>Permisos de organización: {principal.permissions_by_organization[String(org.id)].join(", ")}</small>}
            {orgBranches.length ? orgBranches.map(branch => <div className="pri-ai-scope-branch" key={branch.id}>
              <span>{branch.name}</span><small>{principal.is_super_admin ? "Acceso global" : (principal.permissions_by_branch[String(branch.id)]?.join(", ") || "Sin permisos asignados")}</small>
            </div>) : <small>No hay sucursales accesibles en esta organización.</small>}
          </div>;
        })}
      </div>}
    </div>
    <section className="pri-ai-shell">
      <header className="pri-ai-header">
        <div className="pri-ai-orb"><Sparkles size={20}/></div>
        <div className="pri-ai-header-copy"><b>PRI AI · Asistente inteligente</b><small>{selectedOrganization?.name ?? organizationName} · {roleLabel}</small></div>
        <span className="pri-ai-status"><i/> Sesión autenticada</span>
      </header>
      <div className="pri-ai-intro">Conversa con tu asistente. Las respuestas y consultas de datos respetan tu organización, tus sucursales y los permisos de tu cuenta.</div>
      <div className="pri-ai-chat-toolbar">
        {selectableOrganizations.length > 1 && <><label htmlFor="pri-ai-organization">Organización</label><select id="pri-ai-organization" value={selectedOrganizationId} onChange={event => setSelectedOrganizationId(event.target.value ? Number(event.target.value) : "")}><option value="">Seleccionar organización…</option>{selectableOrganizations.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}</select></>}
        <label htmlFor="pri-ai-branch">Sucursal de consulta</label>
        <select id="pri-ai-branch" value={selectedBranchId} onChange={event => setSelectedBranchId(event.target.value ? Number(event.target.value) : "")}>
          <option value="">Seleccionar sucursal…</option>
          {allowedBranches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
        </select>
        <small>{selectedOrganization ? selectedOrganization.name + (selectedBranch ? " · " + selectedBranch.name : "") : "Selecciona una organización y sucursal para consultar datos operativos."}</small>
      </div>
      <div className="pri-ai-font-controls" aria-label="Controles del chat">
        <button type="button" className="pri-ai-new-chat" onClick={startNewChat} disabled={busy || (!messages.length && !prompt && !error)} aria-label="Crear un nuevo chat" title="Limpiar la conversación actual y comenzar otra"><MessageSquarePlus size={14}/> Nuevo chat</button>
        <span>Tamaño del texto</span>
        <button type="button" onClick={() => setFontSize(size => Math.max(10, size - 1))} disabled={fontSize <= 10} aria-label="Reducir tamaño de fuente">A− <Minus size={12}/></button>
        <small>{fontSize}px</small>
        <button type="button" onClick={() => setFontSize(size => Math.min(18, size + 1))} disabled={fontSize >= 18} aria-label="Aumentar tamaño de fuente">A+ <Plus size={12}/></button>
      </div>
      <div className="pri-ai-messages" aria-live="polite">
        {!messages.length && <div className="pri-ai-empty">
          <div className="pri-ai-empty-icon">✧</div><h2>¿En qué puedo ayudarte?</h2>
          <p>Pregunta sobre PRI, solicita orientación o analiza la información de las sucursales a las que tienes acceso.</p>
          <div className="pri-ai-suggestions">{suggestions.map(item => <button type="button" key={item.label} onClick={() => void send(item.prompt)}><span>{item.label}</span><small>{item.prompt}</small></button>)}</div>
        </div>}
        {messages.map((message, index) => <div className={"pri-ai-message " + message.role} key={index}>
          <span className="pri-ai-message-avatar">{message.role === "assistant" ? <Bot size={17}/> : <User size={16}/>}</span>
          <div className="pri-ai-message-body"><p style={{ fontSize: `${fontSize}px` }}>{formatChatText(message.content)}</p>{message.diagnostics && <small>{message.diagnostics}</small>}{message.role === "assistant" && <button type="button" className="pri-ai-message-speak" onClick={() => speak(message.content)} aria-label={speaking ? "Detener lectura" : "Escuchar respuesta"} title={speaking ? "Detener lectura" : "Escuchar respuesta"}>{speaking ? <VolumeX size={14}/> : <Volume2 size={14}/>}</button>}</div>
        </div>)}
        {busy && <div className="pri-ai-thinking"><span/><span/><span/> PRI AI está preparando tu respuesta…</div>}
      </div>
      {error && <div className="error-banner pri-ai-error" role="alert">{error}</div>}
      <form className="pri-ai-compose" onSubmit={event => { event.preventDefault(); void send(); }}>
        <textarea value={prompt} onChange={event => setPrompt(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (!busy && prompt.trim()) void send(); } }} placeholder="Escribe o dicta tu pregunta aquí…" rows={2} maxLength={4000} disabled={busy}/>
        <button type="button" className={listening ? "active" : ""} onClick={toggleListening} aria-label={listening ? "Detener micrófono" : "Dictar pregunta"} title={listening ? "Detener micrófono" : "Dictar pregunta"}>{listening ? <MicOff size={17}/> : <Mic size={17}/>}</button>
        <button type="submit" disabled={busy || !prompt.trim()} aria-label="Enviar pregunta"><Send size={18}/></button>
      </form>
      <div className="pri-ai-foot"><ShieldCheck size={14}/> Consultas autorizadas de solo lectura · PRI AI no ejecuta cambios ni operaciones de escritura.</div>
    </section>
    <div className="pri-ai-footnote">PRI AI puede equivocarse. Verifica los datos importantes antes de tomar decisiones.</div>
  </div>;
}