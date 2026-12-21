// The cut, in frames at 30 fps. One place to change the length of a scene.
// The scenes change on notes of the music: chimes ring at 12.19, 25.30 and
// 29.68 seconds into the film, which are frames 366, 759 and 890. The
// shots of the baths change on chimes too (Baths.tsx). The film's first
// title takes three seconds more than the track gives it, so three seconds
// of the track are heard twice under the garden (scripts/mix_film.py), and
// every one of these chimes rings three seconds later than in the track.
//
// The sky begins before the baths end. Over the frames the two share, the
// last bath shot, the rose, dissolves into the sky, and the sky is whole on
// the second chime. The title's scene begins on the frame the camera comes
// to rest, which is the third. Sky.tsx begins to clear the middle of the
// chart for the title a little before that.
export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;

export const SCENES = [
  { id: "garden", title: "The garden", from: 0, to: 366 },
  { id: "baths", title: "The baths", from: 366, to: 760 },
  { id: "sky", title: "The sky", from: 716, to: 890 },
  {
    id: "title",
    title: "Shekhinah: The Divine Feminine",
    from: 890,
    to: 1080,
  },
] as const;

export const DURATION = SCENES[SCENES.length - 1].to;
