// The cut, in frames at 30 fps. One place to change the length of a scene.
// The scenes change on the strong chimes of the music, which ring at 9.19,
// 12.91, 16.58 and 19.98 seconds into the track: frames 276, 387, 497 and
// 599. The first is the change from the garden to the baths, and the others
// are the changes from bath to bath (Baths.tsx).
//
// Neighbours share frames, and the later scene comes up through the earlier
// one over them: the baths through the great leaf, half way up on the first
// chime, and the sky through the last bath, the rose. The title's scene
// begins on the frame the camera comes to rest. Sky.tsx clears the middle of
// the chart, and begins to write, a little before that.
export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;

export const SCENES = [
  { id: "garden", title: "The garden", from: 0, to: 291 },
  { id: "baths", title: "The baths", from: 261, to: 733 },
  { id: "sky", title: "The sky", from: 689, to: 863 },
  {
    id: "title",
    title: "Shekhinah: The Divine Feminine",
    from: 863,
    to: 990,
  },
] as const;

export const DURATION = SCENES[SCENES.length - 1].to;
