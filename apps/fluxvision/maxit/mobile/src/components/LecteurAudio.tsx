import Ionicons from '@expo/vector-icons/Ionicons';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { useEffect, useRef } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { C } from '../lib/theme';

const fmt = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const BARRES = [6, 12, 18, 10, 22, 14, 8, 16, 20, 12, 7, 15, 19, 9, 13, 21, 11, 6, 14, 17, 10, 8];

/** Lecteur de note vocale façon messagerie : bouton lecture + forme d'onde + durée. */
export function LecteurAudio({ uri, clair = false, autoPlay = false }: { uri: string; clair?: boolean; autoPlay?: boolean }) {
  const player = useAudioPlayer(uri, { updateInterval: 250 });
  const st = useAudioPlayerStatus(player);
  const lance = useRef(false);

  useEffect(() => {
    if (autoPlay && st.isLoaded && !lance.current) {
      lance.current = true;
      player.play();
    }
  }, [autoPlay, st.isLoaded, player]);

  useEffect(() => {
    if (st.didJustFinish) player.seekTo(0).catch(() => undefined);
  }, [st.didJustFinish, player]);

  const avance = st.duration > 0 ? st.currentTime / st.duration : 0;
  const coul = clair ? '#FFFFFF' : C.orange;
  const coulFaible = clair ? 'rgba(255,255,255,0.45)' : C.texte3;
  return (
    <View style={s.ligne}>
      <Pressable
        onPress={() => (st.playing ? player.pause() : player.play())}
        style={[s.bouton, { backgroundColor: clair ? 'rgba(0,0,0,0.18)' : C.orangeSombre }]}
        accessibilityLabel={st.playing ? 'Mettre en pause' : 'Écouter la note vocale'}>
        <Ionicons name={st.playing ? 'pause' : 'play'} size={18} color={coul} />
      </Pressable>
      <View style={s.onde}>
        {BARRES.map((h, i) => (
          <View key={i} style={[s.barre, { height: h, backgroundColor: i / BARRES.length <= avance ? coul : coulFaible }]} />
        ))}
      </View>
      <Text style={[s.duree, { color: clair ? '#FFFFFF' : C.texte2 }]}>
        {st.isLoaded ? fmt(st.playing || st.currentTime > 0 ? st.currentTime : st.duration) : '…'}
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  ligne: { flexDirection: 'row', alignItems: 'center', gap: 10, minWidth: 210 },
  bouton: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  onde: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 2.5, height: 26 },
  barre: { width: 3, borderRadius: 2 },
  duree: { fontSize: 12, fontVariant: ['tabular-nums'], minWidth: 30, textAlign: 'right' },
});
