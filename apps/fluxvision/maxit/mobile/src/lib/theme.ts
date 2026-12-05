// Thème sombre inspiré de Max it : fond noir, cartes gris anthracite, accent orange.
export const C = {
  fond: '#000000',
  carte: '#1C1C1E',
  carte2: '#2A2A2C',
  bord: '#333336',
  orange: '#FF7900',
  orangeSombre: '#3A2410',
  texte: '#FFFFFF',
  texte2: '#B5B5B8',
  texte3: '#7C7C80',
  vert: '#32C766',
  vertSombre: '#123A22',
  rouge: '#FF5A4E',
  rougeSombre: '#3F1815',
  jaune: '#FFCC00',
  jauneSombre: '#3A3110',
  bulleMoi: '#FF7900',
  bulleIA: '#1F1F22',
};

export const R = { s: 10, m: 16, l: 22, pill: 999 };
export const E = { xs: 4, s: 8, m: 12, l: 16, xl: 24 };

export const verdictStyle = {
  favorable: { couleur: C.vert, fond: C.vertSombre, libelle: 'Favorable', icone: 'checkmark-circle' as const },
  mitige: { couleur: C.jaune, fond: C.jauneSombre, libelle: 'À étudier', icone: 'alert-circle' as const },
  risque: { couleur: C.rouge, fond: C.rougeSombre, libelle: 'Risqué', icone: 'close-circle' as const },
};
