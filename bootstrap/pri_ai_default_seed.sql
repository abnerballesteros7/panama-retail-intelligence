-- PRI global default model for a clean tenant database; not customer data.
INSERT INTO public.pri_ai_settings (id, model)
VALUES (1, '@cf/qwen/qwen3.8-27b')
ON CONFLICT (id) DO UPDATE SET model = EXCLUDED.model, updated_at = now();
