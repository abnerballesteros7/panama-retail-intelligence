import { useEffect, useRef, useState } from "react";
import { Bot, MessageCircle, Mic, MicOff, Minus, Send, ShieldCheck, Volume2, VolumeX, X } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Principal } from "../lib/workspace";

type Props = { principal: Principal };
type Message = { role: "user" | "assistant"; content: string };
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

export function PriAIFloatingAssistant({ principal }: Props) {
  const organizations = principal.organizations.filter(org =>
    principal.enabled_modules_by_organization[String(org.id)]?.includes("pri_intelligence"));
  const [open, setOpen] = useState(false);
  const [minimized, setMinimized] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [prompt, setPrompt] = useState("");
  const [organizationId, setOrganizationId] = useState<number | "">(organizations.length === 1 ? organizations[0].id : "");
  const [branchId, setBranchId] = useState<number | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const recognitionRef = useRef<Recognition | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const branches = principal.branches.filter(branch =>
    branch.organization_id === organizationId && (principal.is_super_admin ||
      ["sales.read", "inventory.read", "products.read"].some(permission =>
        principal.permissions_by_branch[String(branch.id)]?.includes(permission)) ||
      (principal.enabled_modules_by_organization[String(branch.organization_id)]?.includes("foodtrace") &&
        principal.permissions_by_branch[String(branch.id)]?.includes("inventory.read"))));

  useEffect(() => {
    setBranchId(branches.length === 1 ? branches[0].id : "");
  }, [organizationId, principal.branches]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy, open, minimized]);

  useEffect(() => () => {
    recognitionRef.current?.stop();
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }, []);

  function toggleListening() {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const speechWindow = window as SpeechWindow;
    const RecognitionConstructor = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition;
    if (!RecognitionConstructor) {
      setError("El reconocimiento de voz no está disponible en este navegador. Puedes escribir tu pregunta.");
      return;
    }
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
    recognition.onerror = () => {
      setListening(false);
      setError("No se pudo capturar el audio. Comprueba el permiso del micrófono e inténtalo otra vez.");
    };
    recognition.onend = () => setListening(false);
    recognitionRef.current = recognition;
    try { recognition.start(); setListening(true); }
    catch { setListening(false); setError("No se pudo iniciar el micrófono. Inténtalo nuevamente."); }
  }

  function speak(text: string) {
    if (!("speechSynthesis" in window)) {
      setError("La lectura en voz alta no está disponible en este navegador.");
      return;
    }
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "es-PA";
    utterance.rate = 1;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  }

  async function send() {
    const question = prompt.trim();
    if (!question || busy) return;
    if (!supabase) { setError("La conexión de PRI no está disponible."); return; }
    if (!organizationId) { setError("Selecciona una organización con PRI Intelligence habilitado."); return; }
    const next: Message[] = [...messages, { role: "user" as const, content: question }].slice(-12);
    setMessages(previous => [...previous, { role: "user" as const, content: question }].slice(-24));
    setPrompt("");
    setError("");
    setBusy(true);
    try {
      const { data: { session } } = await supabase.auth.getSession();
      if (!session?.access_token) throw new Error("Tu sesión expiró. Inicia sesión nuevamente.");
      const response = await fetch("/api/pri-ai", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token, ...(anonKey ? { apikey: anonKey } : {}) },
        body: JSON.stringify({ messages: next, organizationId, branchId: branchId === "" ? null : branchId }),
      });
      const payload = await response.json() as { reply?: string; error?: string };
      if (!response.ok) throw new Error(payload.error || "PRI AI no pudo procesar la consulta.");
      setMessages(previous => [...previous, { role: "assistant" as const, content: payload.reply || "No se recibió una respuesta." }].slice(-24));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo conectar con PRI AI.");
    } finally { setBusy(false); }
  }

  if (!organizations.length) return null;
  return <div className="pri-ai-float">
    {open && !minimized && <section className="pri-ai-float-panel" aria-label="Asistente flotante PRI AI">
      <header className="pri-ai-float-header">
        <span className="pri-ai-float-mark"><Bot size={19}/></span>
        <span className="pri-ai-float-title"><b>PRI AI</b><small>Asistente de tu Workspace</small></span>
        <button type="button" onClick={() => setMinimized(true)} aria-label="Minimizar chat"><Minus size={17}/></button>
        <button type="button" onClick={() => { setOpen(false); setMinimized(false); }} aria-label="Cerrar chat"><X size={17}/></button>
      </header>
      <div className="pri-ai-float-scope">
        <select aria-label="Organización" value={organizationId} onChange={event => setOrganizationId(event.target.value ? Number(event.target.value) : "")}>
          <option value="">Seleccionar organización</option>
          {organizations.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}
        </select>
        <select aria-label="Sucursal autorizada" value={branchId} onChange={event => setBranchId(event.target.value ? Number(event.target.value) : "")} disabled={!organizationId}>
          <option value="">Todas / seleccionar sucursal</option>
          {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
        </select>
      </div>
      <div className="pri-ai-float-messages" aria-live="polite">
        {!messages.length && <div className="pri-ai-float-empty"><Bot size={24}/><b>¿En qué puedo ayudarte?</b><span>Consulta PRI con el alcance autorizado de tu cuenta.</span></div>}
        {messages.map((message, index) => <article className={"pri-ai-float-message " + message.role} key={index}>
          <span>{message.content}</span>
          {message.role === "assistant" && <button type="button" onClick={() => speak(message.content)} aria-label={speaking ? "Detener lectura" : "Escuchar respuesta"}>{speaking ? <VolumeX size={14}/> : <Volume2 size={14}/>}</button>}
        </article>)}
        {busy && <div className="pri-ai-float-thinking">PRI AI está preparando tu respuesta…</div>}
        <div ref={messagesEndRef}/>
      </div>
      {error && <p className="pri-ai-float-error" role="alert">{error}</p>}
      <form className="pri-ai-float-compose" onSubmit={event => { event.preventDefault(); void send(); }}>
        <textarea value={prompt} onChange={event => setPrompt(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (!busy && prompt.trim()) void send(); } }} placeholder="Escribe o dicta tu pregunta…" rows={1} maxLength={4000} disabled={busy}/>
        <button type="button" className={listening ? "active" : ""} onClick={toggleListening} aria-label={listening ? "Detener micrófono" : "Dictar pregunta"} title={listening ? "Detener micrófono" : "Dictar pregunta"}>{listening ? <MicOff size={17}/> : <Mic size={17}/>}</button>
        <button type="submit" disabled={busy || !prompt.trim()} aria-label="Enviar pregunta"><Send size={17}/></button>
      </form>
      <footer className="pri-ai-float-foot"><ShieldCheck size={12}/> Sesión y permisos verificados por PRI</footer>
    </section>}
    {open && minimized && <button type="button" className="pri-ai-float-minimized" onClick={() => setMinimized(false)}>PRI AI · Continuar chat</button>}
    <button type="button" className="pri-ai-float-launcher" onClick={() => { setOpen(value => !value); setMinimized(false); }} aria-label={open ? "Cerrar PRI AI" : "Abrir PRI AI"} title="Abrir PRI AI">
      {open ? <X size={21}/> : <><MessageCircle size={21}/><span>PRI AI</span></>}
    </button>
  </div>;
}
