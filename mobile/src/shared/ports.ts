export interface ConnectivityMonitor {
  isOnline(): Promise<boolean>;
  /** Devuelve la función para cancelar la suscripción. */
  subscribe(listener: (online: boolean) => void): () => void;
}
