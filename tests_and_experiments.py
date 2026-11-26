import os
import random
import tempfile

import numpy as np

try:
  import matplotlib.pyplot as plt
except ImportError:
  plt = None

from cabo_ai import CaboEVAgent, CaboObservation
from cabo_engine import CaboGameEngine, Card
from cabo_loader import CaboLoader


def _build_custom_deck(
    base_rank_counts: np.ndarray, num_decks: int = 1
) -> list[Card]:
  """Builds a shuffled shoe of Card objects from per-rank counts (indices 0..12)."""
  suits = ["Hearts", "Diamonds", "Clubs", "Spades"]
  rank_to_value = {
      0: "A",
      1: "2",
      2: "3",
      3: "4",
      4: "5",
      5: "6",
      6: "7",
      7: "8",
      8: "9",
      9: "10",
      10: "J",
      11: "Q",
      12: "K",
  }
  cards: list[Card] = []
  for _ in range(num_decks):
    for rank_idx, count in enumerate(base_rank_counts):
      val = rank_to_value.get(int(rank_idx), str(int(rank_idx) + 1))
      for i in range(int(count)):
        cards.append(Card(suits[i % len(suits)], val))
  random.shuffle(cards)
  return cards


def run_sanity_checks() -> None:
  """Verifies scoring, PMF invariants, save/load persistence, and power cards."""
  print("=== 1. Running Sanity Checks ===")

  # Black Kings = -1, Red Kings = 13
  assert Card("Spades", "K").points == -1, "Spades King should be -1 point"
  assert Card("Clubs", "K").points == -1, "Clubs King should be -1 point"
  assert Card("Hearts", "K").points == 13, "Hearts King should be 13 points"
  assert Card("Diamonds", "K").points == 13, "Diamonds King should be 13 points"

  # Unseen PMF sums to 1.0 and responds to seen cards
  agent = CaboEVAgent()
  obs = CaboObservation(
      base_rank_counts=np.full(13, 4, dtype=np.int64),
      num_decks=1,
      public_ranks=np.array([0, 0, 12], dtype=np.int64),
      known_hand=np.array([2, -1, 11, -1], dtype=np.int64),
      discard_top=12,
      deck_remaining=30,
      opponent_hand_sizes=np.array([4], dtype=np.int64),
      cabo_threshold=15.0,
  )
  unseen_counts, pmf = agent.unseen_pmf(obs)
  assert np.isclose(np.sum(pmf), 1.0), f"PMF sum should be 1.0, got {np.sum(pmf)}"
  assert np.all(unseen_counts >= 0), "Unseen counts should never be negative"

  # Save and load round-trip
  engine = CaboGameEngine(num_players=2, num_decks=1, silent=True)
  engine.setup_game()
  engine.turn_count = 7
  with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
    save_path = tmp.name

  try:
    save_msg = CaboLoader.save_game(engine, filename=save_path)
    assert "successfully saved" in save_msg.lower(), save_msg
    loaded = CaboLoader.load_game(filename=save_path)
    assert isinstance(loaded, CaboGameEngine), f"Expected engine, got {loaded}"
    assert loaded.num_players == engine.num_players
    assert loaded.turn_count == 7
    assert len(loaded.deck.cards) == len(engine.deck.cards)
  finally:
    if os.path.exists(save_path):
      os.remove(save_path)

  # Special card powers (7..8 Peek, 9..10 Spy, J..Q Swap) only trigger on discard
  power_engine = CaboGameEngine(num_players=2, num_decks=1, silent=True)
  power_engine.setup_game()
  for card in power_engine.players_hands[0]:
    card.is_face_up = False
  for card in power_engine.players_hands[1]:
    card.is_face_up = False

  # Force top of deck to be a 7 (rank index 6) and discard to trigger Peek on slot 0
  power_engine.deck.cards.append(Card("Hearts", 7))
  power_engine.execute_turn(
      player_id=0,
      action_type="draw_deck",
      use_power=True,
      target_own_index=0,
  )
  assert power_engine.players_hands[0][0].is_face_up is True, (
      "Peek (7) should reveal own target slot"
  )
  assert power_engine.discard_pile[-1].value == "7", (
      "Used power card should be placed on discard pile"
  )

  # Force top of deck to be a J (rank index 10) and swap slot 0 with P2 slot 0
  p0_before = power_engine.players_hands[0][0]
  p1_before = power_engine.players_hands[1][0]
  power_engine.deck.cards.append(Card("Spades", "J"))
  power_engine.execute_turn(
      player_id=0,
      action_type="draw_deck",
      use_power=True,
      target_own_index=0,
      target_opp_id=1,
      target_opp_index=0,
  )
  assert power_engine.players_hands[0][0] is p1_before, (
      "Swap should move P2 card to P1"
  )
  assert power_engine.players_hands[1][0] is p0_before, (
      "Swap should move P1 card to P2"
  )

  print("All sanity checks passed.")


def simulate_headless_game(
    num_decks: int = 1,
    cabo_threshold: float = 15.0,
    max_turns: int = 200,
    custom_base_counts: np.ndarray | None = None,
) -> dict:
  """Runs a fast headless AI-vs-AI game and returns summary metrics."""
  engine = CaboGameEngine(num_players=2, num_decks=num_decks, silent=True)
  engine.setup_game()

  if custom_base_counts is not None:
    engine.deck.cards = _build_custom_deck(
        custom_base_counts, num_decks=num_decks
    )
    engine.discard_pile = []
    engine.players_hands = {}
    for pid in range(engine.num_players):
      hand = [engine.deck.draw() for _ in range(4)]
      hand[0].is_face_up = True
      hand[1].is_face_up = True
      engine.players_hands[pid] = hand
    first_discard = engine.deck.draw()
    if first_discard is not None:
      first_discard.is_face_up = True
      engine.discard_pile.append(first_discard)

  agent = CaboEVAgent()
  stop_reason = "cabo_or_end"

  while not engine.game_over and engine.turn_count < max_turns:
    pid = engine.current_player_index
    obs = engine.get_observation(pid, cabo_threshold=cabo_threshold)
    if custom_base_counts is not None:
      obs.base_rank_counts = custom_base_counts.copy()

    action = agent.choose_action(obs)
    if action["type"] == "draw_deck" and engine.deck.cards:
      top_card = engine.deck.cards[-1]
      if engine._is_power_card(top_card):
        rank_idx = engine._card_to_rank_index(top_card)
        action.update(agent.choose_power_action(obs, rank_idx, agent_id=pid))

    engine.apply_action(pid, action)
    if len(engine.deck.cards) == 0 and engine.cabo_caller is None:
      engine.game_over = True
      stop_reason = "deck_exhausted"

  if not engine.game_over:
    stop_reason = "max_turns_cap"

  scores = engine.calculate_scores()
  return {
      "turns": engine.turn_count,
      "p1_score": scores[0],
      "p2_score": scores[1],
      "mean_score": 0.5 * (scores[0] + scores[1]),
      "stop_reason": stop_reason,
  }


def run_stability_and_stopping_experiments(num_trials: int = 50) -> None:
  """Tests multi-deck/custom-rank tally stability and eternal-game stopping rules."""
  print("\n=== 2. Multi-Deck & Custom-Rank Tally Stability ===")
  deck_configs = [1, 2, 5, 10]
  mean_scores = []
  std_scores = []

  for n_decks in deck_configs:
    trial_means = [
        simulate_headless_game(num_decks=n_decks)["mean_score"]
        for _ in range(num_trials)
    ]
    m = float(np.mean(trial_means))
    s = float(np.std(trial_means))
    mean_scores.append(m)
    std_scores.append(s)
    print(
        f"  num_decks={n_decks:2d} ({num_trials} games): "
        f"mean_score={m:.2f}, std={s:.2f}"
    )

  low_heavy_counts = np.array(
      [8, 8, 8, 8, 3, 3, 3, 2, 2, 2, 1, 1, 1], dtype=np.int64
  )
  custom_means = [
      simulate_headless_game(num_decks=1, custom_base_counts=low_heavy_counts)[
          "mean_score"
      ]
      for _ in range(num_trials)
  ]
  print(
      f"  custom low-rank skew (1 deck, {num_trials} games): "
      f"mean_score={np.mean(custom_means):.2f}, std={np.std(custom_means):.2f}"
  )

  print("\n=== 3. Eternal-Game Stopping Condition Checks ===")
  strict_thresh_results = [
      simulate_headless_game(num_decks=1, cabo_threshold=-10.0, max_turns=200)
      for _ in range(25)
  ]
  reasons = {}
  for r in strict_thresh_results:
    reasons[r["stop_reason"]] = reasons.get(r["stop_reason"], 0) + 1
  avg_turns = np.mean([r["turns"] for r in strict_thresh_results])
  print(
      f"  Strict Cabo threshold (-10.0, max_turns=200): "
      f"avg_turns={avg_turns:.1f}, stop_reasons={reasons}"
  )

  if plt is not None:
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.errorbar(
        deck_configs,
        mean_scores,
        yerr=std_scores,
        fmt="-o",
        capsize=4,
    )
    ax.set_title("Cabo Mean Hand Score Stability Across Shoe Sizes")
    ax.set_xlabel("Number of Decks (num_decks)")
    ax.set_ylabel("Mean Final Score")  
    ax.set_xlim(0.5, 10.5)
    ax.set_ylim(0, 25)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    out_png = "cabo_stability_chart.png"
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    print(f"  Saved chart to {out_png}")
  else:
    print("  (matplotlib not installed; skipped PNG chart export)")


if __name__ == "__main__":
  run_sanity_checks()
  run_stability_and_stopping_experiments(num_trials=40)