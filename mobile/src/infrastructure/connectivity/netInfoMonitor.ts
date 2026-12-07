import NetInfo, { type NetInfoState } from "@react-native-community/netinfo";
import type { ConnectivityMonitor } from "../../shared/ports";

const online = (s: NetInfoState) => Boolean(s.isConnected) && s.isInternetReachable !== false;

export class NetInfoMonitor implements ConnectivityMonitor {
  async isOnline() { return online(await NetInfo.fetch()); }
  subscribe(listener: (online: boolean) => void) {
    return NetInfo.addEventListener((s) => listener(online(s)));
  }
}
