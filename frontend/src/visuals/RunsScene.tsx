// A message without its picture: lines of [count, colour] entries. Shown as given, never decoded.

import { MessageLine } from "./PixelScene";
import type { RunsScene as RunsSceneData } from "./types";

export default function RunsScene({ scene }: { scene: RunsSceneData }) {
  const description = scene.lines
    .map((line, i) => `Message ${i + 1}: ${line.map(([count, colour]) => `${count} ${colour}`).join(", ")}`)
    .join(". ");
  return (
    <figure className="scene runs" role="img" aria-label={description}>
      <div className="messages" aria-hidden="true">
        {scene.lines.map((line, i) => (
          <MessageLine key={i} label={scene.lines.length > 1 ? `Message ${i + 1}` : "Message"}
            runs={line.map(([length, colour]) => ({ length, colour }))} />
        ))}
      </div>
    </figure>
  );
}
