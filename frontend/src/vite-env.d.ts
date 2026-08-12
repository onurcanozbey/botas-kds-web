/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend API kök adresi. Boşsa Vite proxy'si üzerinden göreli /api kullanılır. */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
