import {
  AbsoluteFill,
  Composition,
  Easing,
  interpolate,
  Sequence,
  useCurrentFrame,
} from "remotion";
import { Baths } from "./Baths";
import { Garden } from "./Garden";
import { Sky } from "./Sky";
import { DURATION, FPS, HEIGHT, SCENES, WIDTH } from "./timing";

// The frame, the length and the scene boundaries are set in timing.ts.
export const MyComposition = () => {
  return (
    <Composition
      id="Promo"
      component={Promo}
      durationInFrames={DURATION}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
    />
  );
};

const Promo: React.FC = () => {
  const frame = useCurrentFrame();
  const [garden, baths, sky, title] = SCENES;
  // A scene comes up through the one before it: a slow dissolve, over the
  // frames the two share. The baths come up through the great leaf, and the
  // sky through the last of the baths.
  const comesUp = (from: number, to: number) =>
    interpolate(frame, [from, to], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.inOut(Easing.sin),
    });
  return (
    <AbsoluteFill style={{ backgroundColor: "#d9c9a3" }}>
      <Sequence
        from={garden.from}
        durationInFrames={garden.to - garden.from}
        name={garden.title}
      >
        <Garden />
      </Sequence>
      <Sequence
        from={baths.from}
        durationInFrames={baths.to - baths.from}
        name={baths.title}
      >
        <AbsoluteFill style={{ opacity: comesUp(baths.from, garden.to) }}>
          <Baths />
        </AbsoluteFill>
      </Sequence>
      {/* The title is written over the sky, so the two run as one. */}
      <Sequence
        from={sky.from}
        durationInFrames={title.to - sky.from}
        name={`${sky.title} and the title`}
      >
        <AbsoluteFill style={{ opacity: comesUp(sky.from, baths.to) }}>
          <Sky titleFrom={title.from - sky.from} length={title.to - sky.from} />
        </AbsoluteFill>
      </Sequence>
    </AbsoluteFill>
  );
};
