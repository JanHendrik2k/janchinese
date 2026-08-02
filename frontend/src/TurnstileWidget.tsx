import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";

const TURNSTILE_SCRIPT_ID = "cloudflare-turnstile-script";
const TURNSTILE_SCRIPT_URL = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

interface TurnstileRenderOptions {
  sitekey: string;
  action: string;
  size: "flexible" | "compact";
  theme: "auto";
  "response-field": false;
  callback: (token: string) => void;
  "expired-callback": () => void;
  "error-callback": () => void;
  "unsupported-callback": () => void;
}

interface TurnstileApi {
  render(container: HTMLElement, options: TurnstileRenderOptions): string;
  reset(widgetId: string): void;
  remove(widgetId: string): void;
}

type TurnstileWindow = Window & { turnstile?: TurnstileApi };

export interface TurnstileWidgetHandle {
  reset(): void;
}

interface TurnstileWidgetProps {
  siteKey: string;
  action: string;
  onTokenChange: (token: string | null) => void;
}

let turnstileLoadPromise: Promise<TurnstileApi> | null = null;

const TurnstileWidget = forwardRef<TurnstileWidgetHandle, TurnstileWidgetProps>(function TurnstileWidget(
  { siteKey, action, onTokenChange },
  ref
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const widgetIdRef = useRef<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useImperativeHandle(ref, () => ({
    reset() {
      const turnstile = (window as TurnstileWindow).turnstile;
      if (turnstile && widgetIdRef.current !== null) {
        turnstile.reset(widgetIdRef.current);
      }
    }
  }), []);

  useEffect(() => {
    let cancelled = false;
    onTokenChange(null);
    setLoadError(null);

    loadTurnstile()
      .then((turnstile) => {
        if (cancelled || containerRef.current === null) {
          return;
        }

        const widgetContainer = containerRef.current;
        widgetIdRef.current = turnstile.render(widgetContainer, {
          sitekey: siteKey,
          action,
          size: widgetContainer.clientWidth < 300 ? "compact" : "flexible",
          theme: "auto",
          "response-field": false,
          callback: (token) => {
            setLoadError(null);
            onTokenChange(token);
          },
          "expired-callback": () => onTokenChange(null),
          "error-callback": () => {
            onTokenChange(null);
            setLoadError("Verification failed to load and will retry automatically.");
          },
          "unsupported-callback": () => {
            onTokenChange(null);
            setLoadError("This browser does not support human verification.");
          }
        });
      })
      .catch(() => {
        if (!cancelled) {
          setLoadError("Human verification could not be loaded. Check your connection and try again.");
        }
      });

    return () => {
      cancelled = true;
      const turnstile = (window as TurnstileWindow).turnstile;
      if (turnstile && widgetIdRef.current !== null) {
        turnstile.remove(widgetIdRef.current);
      }
      widgetIdRef.current = null;
    };
  }, [action, onTokenChange, siteKey]);

  return (
    <div className="turnstile-control">
      <div ref={containerRef} aria-label="Human verification challenge" />
      {loadError && <small className="turnstile-error" role="status">{loadError}</small>}
    </div>
  );
});

function loadTurnstile() {
  const turnstileWindow = window as TurnstileWindow;
  if (turnstileWindow.turnstile) {
    return Promise.resolve(turnstileWindow.turnstile);
  }
  if (turnstileLoadPromise !== null) {
    return turnstileLoadPromise;
  }

  turnstileLoadPromise = new Promise<TurnstileApi>((resolve, reject) => {
    const script = document.createElement("script");
    script.id = TURNSTILE_SCRIPT_ID;
    script.src = TURNSTILE_SCRIPT_URL;
    script.async = true;
    script.defer = true;
    script.onload = () => {
      const turnstile = (window as TurnstileWindow).turnstile;
      if (turnstile) {
        resolve(turnstile);
      } else {
        reject(new Error("Turnstile did not initialize"));
      }
    };
    script.onerror = () => reject(new Error("Turnstile script failed to load"));
    document.head.appendChild(script);
  }).catch((error) => {
    document.getElementById(TURNSTILE_SCRIPT_ID)?.remove();
    turnstileLoadPromise = null;
    throw error;
  });

  return turnstileLoadPromise;
}

export default TurnstileWidget;
