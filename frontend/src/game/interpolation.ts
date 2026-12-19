export type PlayerSide = "left" | "right";

type Position = { x: number; y: number };

export type GameSettings = {
  width: number;
  height: number;
  ball_speed: number;
  ball_radius: number;
  paddle_width: number;
  paddle_height: number;
  paddle_speed: number;
  paddle_inset: number;
  power_ups: boolean;
  map: "classic" | "wide";
};

export type GameCustomization = Partial<
  Pick<GameSettings, "ball_speed" | "paddle_height" | "power_ups" | "map">
>;

export type GameState = {
  ball: Position;
  left_paddle: Position;
  right_paddle: Position;
  score: Record<PlayerSide, number>;
  winner: PlayerSide | null;
  game_over: boolean;
  settings?: GameSettings;
};

export type GameSnapshot = {
  type: "state";
  state_seq: number;
  input_ack: Record<PlayerSide, number | null>;
  state: GameState;
};

const TICK_MS = 1000 / 60;
const PLAYOUT_DELAY_TICKS = 3;
const MAX_PLAYOUT_DELAY_TICKS = 2 * PLAYOUT_DELAY_TICKS;
const MAX_SNAPSHOTS = 12;

function interpolatePosition(from: Position, to: Position, progress: number): Position {
  return {
    x: from.x + (to.x - from.x) * progress,
    y: from.y + (to.y - from.y) * progress,
  };
}

export class GameStateBuffer {
  private snapshots: GameSnapshot[] = [];
  private anchorSequence = 0;
  private anchorTime = 0;

  push(snapshot: GameSnapshot, receivedAt: number): void {
    const latest = this.snapshots.at(-1);
    if (latest && snapshot.state_seq <= latest.state_seq) return;

    if (!latest || this.playbackSequence(receivedAt) >= snapshot.state_seq) {
      // Refill the buffer after a stall without replaying older positions.
      this.snapshots = latest ? [latest] : [];
      this.anchorSequence = latest?.state_seq ?? snapshot.state_seq;
      this.anchorTime = receivedAt;
    }

    this.snapshots.push(snapshot);
    if (this.snapshots.length > MAX_SNAPSHOTS) this.snapshots.shift();
  }

  sample(now: number): GameState | undefined {
    const latest = this.snapshots.at(-1);
    if (!latest) return undefined;

    let sequence = this.playbackSequence(now);
    if (latest.state_seq - sequence > MAX_PLAYOUT_DELAY_TICKS) {
      // Restore the normal delay once per rendered frame after a burst.
      this.anchorSequence = latest.state_seq;
      this.anchorTime = now;
      sequence = this.playbackSequence(now);
    }

    const first = this.snapshots[0];
    if (sequence <= first.state_seq) return first.state;

    const nextIndex = this.snapshots.findIndex((snapshot) => snapshot.state_seq > sequence);
    if (nextIndex === -1) return latest.state;

    const previous = this.snapshots[nextIndex - 1];
    const next = this.snapshots[nextIndex];
    const from = previous.state;
    const to = next.state;

    // Scoring resets the ball and a paddle to new positions in a single tick.
    if (to.game_over || from.score.left !== to.score.left || from.score.right !== to.score.right) {
      return from;
    }

    const progress = (sequence - previous.state_seq) / (next.state_seq - previous.state_seq);
    return {
      ...from,
      ball: interpolatePosition(from.ball, to.ball, progress),
      left_paddle: interpolatePosition(from.left_paddle, to.left_paddle, progress),
      right_paddle: interpolatePosition(from.right_paddle, to.right_paddle, progress),
    };
  }

  private playbackSequence(now: number): number {
    return this.anchorSequence + (now - this.anchorTime) / TICK_MS - PLAYOUT_DELAY_TICKS;
  }
}
