/// <reference types="vite/client" />

declare global {
  interface Window {
    turnstile?: {
      render: (container: HTMLElement | string, options: {
        sitekey: string; theme?: "light" | "dark" | "auto";
        size?: "normal" | "compact" | "flexible";
        appearance?: "always" | "execute" | "interaction-only";
        callback?: (token: string) => void;
        "expired-callback"?: () => void;
        "error-callback"?: () => void;
      }) => string;
      reset: (widgetIdOrContainer?: string | HTMLElement) => void;
      remove: (widgetId: string) => void;
    };
  }
}
export {};
