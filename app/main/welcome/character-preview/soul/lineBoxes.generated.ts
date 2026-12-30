// Written by scripts/draw_soul_lines.py: where each picture in public/images/character/soul lies
// on the soul page, in percent of its width and height: left, top, width, height.
export const LINE_BOXES = {
  place_1: [47.575, 14.267, 4.157, 7.368],
  place_2: [28.291, 20.697, 20.439, 3.885],
  place_3: [51.155, 20.764, 19.977, 3.952],
  place_4: [48.152, 23.309, 5.196, 8.573],
  places_2_4: [18.476, 25.988, 24.48, 11.989],
  places_3_4: [56.005, 25.988, 24.942, 11.386],
  places_4_7: [45.612, 39.25, 6.697, 12.123],
  places_5_7: [14.781, 51.574, 29.677, 8.774],
  places_6_7: [55.081, 51.507, 29.446, 8.171],
  place_7: [46.882, 58.875, 5.658, 13.128],
  place_8: [32.102, 71.936, 16.513, 3.081],
  place_9: [50.924, 72.271, 15.358, 2.411],
  place_10: [46.074, 73.677, 5.543, 11.052],
  places_5_7_beside: [23.672, 46.752, 23.326, 5.626],
  places_6_7_beside: [53.464, 46.149, 22.286, 6.631],
  upper: [46.998, 20.898, 5.543, 3.148],
  lower: [46.998, 71.199, 5.543, 3.215],
} as const;
