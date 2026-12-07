import type { ReactNode } from "react";
import { View, type StyleProp, type ViewStyle } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors } from "../theme";

/** Contenedor de pantalla que respeta la barra de estado (evita que el título quede debajo). */
export function Screen({ children, style }: { children?: ReactNode; style?: StyleProp<ViewStyle> }) {
  const insets = useSafeAreaInsets();
  return <View style={[{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top + 8 }, style]}>{children}</View>;
}
