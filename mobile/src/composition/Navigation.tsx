import { Ionicons } from "@expo/vector-icons";
import { createBottomTabNavigator } from "@react-navigation/bottom-tabs";
import { NavigationContainer } from "@react-navigation/native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { AskScreen } from "../features/ask/ui/AskScreen";
import { PillboxScreen } from "../features/pillbox/ui/PillboxScreen";
import { TodayScreen } from "../features/today/ui/TodayScreen";
import { colors, fonts } from "../shared/theme";

const Tab = createBottomTabNavigator();
const icon = (name: keyof typeof Ionicons.glyphMap) =>
  ({ color, size }: { color: string; size: number }) => <Ionicons name={name} color={color} size={size + 4} />;

export function Navigation() {
  const insets = useSafeAreaInsets(); // evita que la barra se mezcle con los botones del sistema
  return (
    <NavigationContainer>
      <Tab.Navigator screenOptions={{
        headerShown: false, tabBarActiveTintColor: colors.primary, tabBarInactiveTintColor: "#4A5A6A",
        tabBarLabelStyle: { fontFamily: fonts.bold, fontSize: 16 },
        tabBarStyle: { height: 72 + insets.bottom, paddingBottom: insets.bottom + 8, paddingTop: 8 },
      }}>
        <Tab.Screen name="Hoy" component={TodayScreen} options={{ tabBarIcon: icon("home-outline") }} />
        <Tab.Screen name="Pastillero" component={PillboxScreen} options={{ tabBarIcon: icon("file-tray-full-outline") }} />
        <Tab.Screen name="Preguntar" component={AskScreen} options={{ tabBarIcon: icon("mic-outline") }} />
      </Tab.Navigator>
    </NavigationContainer>
  );
}
