import { describe, expect, it } from "vitest";
import { GameStateBuffer, type GameSnapshot, type GameState } from "./interpolation";

const TICK_MS = 1000 / 60;
const NETWORK_DELAY_MS = 100;

function snapshot(sequence: number, x: number, overrides: Partial<GameState> = {}): GameSnapshot {
  return {
    type: "state",
    state_seq: sequence,
    input_ack: { left: null, right: null },
    state: {
      ball: { x, y: 200 },
      left_paddle: { x: 20, y: x },
      right_paddle: { x: 770, y: 300 - x },
      score: { left: 0, right: 0 },
      winner: null,
      game_over: false,
      ...overrides,
    },
  };
}

describe("GameStateBuffer", () => {
  it("renders positions between delayed snapshots even when their arrival spacing varies", () => {
    const buffer = new GameStateBuffer();
    expect(buffer.sample(0)).toBeUndefined();

    buffer.push(snapshot(0, 100), NETWORK_DELAY_MS);
    buffer.push(snapshot(1, 110), NETWORK_DELAY_MS + TICK_MS + 8);
    buffer.push(snapshot(2, 120), NETWORK_DELAY_MS + 2 * TICK_MS);

    const rendered = buffer.sample(NETWORK_DELAY_MS + 3.5 * TICK_MS);
    expect(rendered?.ball.x).toBeCloseTo(105);
    expect(rendered?.left_paddle.y).toBeCloseTo(105);
    expect(rendered?.right_paddle.y).toBeCloseTo(195);
  });

  it("ignores repeated and older snapshots and holds the last known state during a stall", () => {
    const buffer = new GameStateBuffer();
    const latest = snapshot(1, 110);
    buffer.push(snapshot(0, 100), NETWORK_DELAY_MS);
    buffer.push(latest, NETWORK_DELAY_MS + TICK_MS);
    buffer.push(snapshot(1, 900), NETWORK_DELAY_MS + 2 * TICK_MS);
    buffer.push(snapshot(0, 800), NETWORK_DELAY_MS + 3 * TICK_MS);
    expect(buffer.sample(390)).toEqual(latest.state);

    buffer.push(snapshot(2, 120), 400);
    buffer.push(snapshot(3, 130), 400 + TICK_MS);
    expect(buffer.sample(420)).toEqual(latest.state);
    expect(buffer.sample(450 + TICK_MS / 2)?.ball.x).toBeCloseTo(115);
  });

  it("recovers its three-tick playback delay after stalled frames arrive together", () => {
    const buffer = new GameStateBuffer();
    const ballX = (sequence: number) => 100 + 10 * sequence;
    const lastBeforeStall = 1;
    const stalledTicks = 21;
    const lastInBurst = lastBeforeStall + stalledTicks;
    const burstTime = NETWORK_DELAY_MS + lastInBurst * TICK_MS;

    buffer.push(snapshot(0, ballX(0)), NETWORK_DELAY_MS);
    buffer.push(snapshot(lastBeforeStall, ballX(lastBeforeStall)), NETWORK_DELAY_MS + TICK_MS);
    expect(buffer.sample(burstTime - 1)?.ball.x).toBe(ballX(lastBeforeStall));

    // The transport delivers 350 ms of queued frames in one burst.
    for (let sequence = lastBeforeStall + 1; sequence <= lastInBurst; sequence++) {
      buffer.push(snapshot(sequence, ballX(sequence)), burstTime);
    }

    expect(buffer.sample(burstTime)?.ball.x).toBeCloseTo(ballX(lastInBurst - 3));
    expect(buffer.sample(burstTime + TICK_MS / 2)?.ball.x).toBeCloseTo(ballX(lastInBurst - 2.5));

    for (let tick = 1; tick <= 8; tick++) {
      const sequence = lastInBurst + tick;
      const arrival = burstTime + tick * TICK_MS;
      buffer.push(snapshot(sequence, ballX(sequence)), arrival);

      expect(buffer.sample(arrival)?.ball.x).toBeCloseTo(ballX(sequence - 3));
      expect(buffer.sample(arrival + TICK_MS / 2)?.ball.x).toBeCloseTo(ballX(sequence - 2.5));
    }
  });

  it("snaps to the new positions when a point resets play", () => {
    const buffer = new GameStateBuffer();
    const before = snapshot(0, 795);
    const after = snapshot(1, 400, { score: { left: 1, right: 0 } });
    buffer.push(before, NETWORK_DELAY_MS);
    buffer.push(after, NETWORK_DELAY_MS + TICK_MS);

    expect(buffer.sample(NETWORK_DELAY_MS + 3.5 * TICK_MS)).toEqual(before.state);
    expect(buffer.sample(NETWORK_DELAY_MS + 4.1 * TICK_MS)).toEqual(after.state);
  });
});
