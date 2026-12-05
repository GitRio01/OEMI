import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { FournisseurEtat } from '../lib/store';
import { C } from '../lib/theme';

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <FournisseurEtat>
        <StatusBar style="light" />
        <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: C.fond } }}>
          <Stack.Screen name="(tabs)" />
        </Stack>
      </FournisseurEtat>
    </SafeAreaProvider>
  );
}
