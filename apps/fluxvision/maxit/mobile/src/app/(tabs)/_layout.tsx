import Ionicons from '@expo/vector-icons/Ionicons';
import { Tabs } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { C } from '../../lib/theme';

type Nom = React.ComponentProps<typeof Ionicons>['name'];

function Icone({ nom, couleur, actif }: { nom: Nom; couleur: string; actif: boolean }) {
  return (
    <View style={[s.pilule, actif && s.piluleActive]}>
      <Ionicons name={nom} size={22} color={couleur} />
    </View>
  );
}

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: C.orange,
        tabBarInactiveTintColor: C.texte,
        tabBarStyle: { backgroundColor: C.fond, borderTopColor: C.carte, height: 72, paddingTop: 6 },
        tabBarLabelStyle: { fontSize: 12, marginTop: 2 },
        sceneStyle: { backgroundColor: C.fond },
      }}>
      <Tabs.Screen
        name="index"
        options={{ title: 'Accueil', tabBarIcon: ({ color, focused }) => <Icone nom={focused ? 'grid' : 'grid-outline'} couleur={color as string} actif={focused} /> }}
      />
      <Tabs.Screen
        name="conseiller"
        options={{
          title: 'Conseiller IA',
          tabBarIcon: ({ color, focused }) => <Icone nom={focused ? 'sparkles' : 'sparkles-outline'} couleur={color as string} actif={focused} />,
        }}
      />
      <Tabs.Screen
        name="analyses"
        options={{
          title: 'Mes analyses',
          tabBarIcon: ({ color, focused }) => <Icone nom={focused ? 'document-text' : 'document-text-outline'} couleur={color as string} actif={focused} />,
        }}
      />
      <Tabs.Screen
        name="reglages"
        options={{
          title: 'Réglages',
          tabBarIcon: ({ color, focused }) => <Icone nom={focused ? 'settings' : 'settings-outline'} couleur={color as string} actif={focused} />,
        }}
      />
    </Tabs>
  );
}

const s = StyleSheet.create({
  pilule: { paddingHorizontal: 16, paddingVertical: 4, borderRadius: 999 },
  piluleActive: { backgroundColor: C.orangeSombre },
});
