import Ionicons from '@expo/vector-icons/Ionicons';
import { Image } from 'expo-image';
import { router } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { C, E } from '../lib/theme';

const logo = require('../../assets/images/orange-logo.png');

export function Entete({ titre, sousTitre }: { titre?: string; sousTitre?: string }) {
  return (
    <View>
      <View style={s.barre}>
        <Image source={logo} style={s.logo} contentFit="cover" accessibilityLabel="Orange" />
        <View style={{ flex: 1 }} />
        <Pressable hitSlop={10} onPress={() => router.navigate('/conseiller')} accessibilityLabel="Ouvrir le conseiller IA">
          <Ionicons name="chatbubble-ellipses-outline" size={24} color={C.texte} />
        </Pressable>
        <Pressable hitSlop={10} onPress={() => router.navigate('/reglages')} accessibilityLabel="Aide et réglages">
          <Ionicons name="help-circle-outline" size={26} color={C.texte} />
        </Pressable>
        <View style={s.avatar}>
          <Ionicons name="person" size={18} color={C.texte3} />
        </View>
      </View>
      {titre ? <Text style={s.titre}>{titre}</Text> : null}
      {sousTitre ? <Text style={s.sous}>{sousTitre}</Text> : null}
    </View>
  );
}

const s = StyleSheet.create({
  barre: { flexDirection: 'row', alignItems: 'center', gap: 20, paddingVertical: E.s },
  logo: { width: 34, height: 34, borderRadius: 4 },
  avatar: { width: 32, height: 32, borderRadius: 16, backgroundColor: C.carte2, alignItems: 'center', justifyContent: 'center' },
  titre: { color: C.texte, fontSize: 26, fontWeight: '700', marginTop: E.l },
  sous: { color: C.texte2, fontSize: 14, marginTop: 4 },
});
