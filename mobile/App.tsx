import { AtkinsonHyperlegible_400Regular, AtkinsonHyperlegible_700Bold } from "@expo-google-fonts/atkinson-hyperlegible";
import { Nunito_800ExtraBold } from "@expo-google-fonts/nunito";
import { useFonts } from "expo-font";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import * as Notifications from "expo-notifications";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AppProvider } from "./src/composition/AppContext";
import { Navigation } from "./src/composition/Navigation";
import { buildContainer, type AppContainer } from "./src/composition/container";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldPlaySound: true,
    shouldSetBadge: false,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});

export default function App() {
  const [fontsLoaded] = useFonts({ Nunito_800ExtraBold, AtkinsonHyperlegible_400Regular, AtkinsonHyperlegible_700Bold });
  const [container, setContainer] = useState<AppContainer | null>(null);

  useEffect(() => {
    let stop: (() => void) | undefined;
    void buildContainer().then((c) => { c.scheduler.start(); stop = () => c.scheduler.stop(); setContainer(c); });
    return () => stop?.();
  }, []);

  if (!fontsLoaded || !container) return <View style={{ flex: 1, justifyContent: "center" }}><ActivityIndicator size="large" /></View>;
  return (
    <SafeAreaProvider>
      <AppProvider value={container}>
        <StatusBar style="dark" />
        <Navigation />
      </AppProvider>
    </SafeAreaProvider>
  );
}

