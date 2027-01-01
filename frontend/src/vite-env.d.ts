/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_EMERGENCY_CONTACT_PLACEHOLDER?: string;
  readonly VITE_EMERGENCY_CONTACT_NUMBER?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
