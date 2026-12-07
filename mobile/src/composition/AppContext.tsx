import { createContext, useContext } from "react";
import type { AppContainer } from "./container";

const Ctx = createContext<AppContainer | null>(null);
export const AppProvider = Ctx.Provider;
export function useApp(): AppContainer {
  const c = useContext(Ctx);
  if (!c) throw new Error("AppProvider ausente");
  return c;
}
