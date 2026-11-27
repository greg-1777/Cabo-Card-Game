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

    assert Card("Spades", "K").points == -1, "Spades King should be -1 point"
    assert Card("Clubs", "K").points == -1, "Clubs King should be -1 point"
    assert Card("Hearts", "K").points == 13, "Hearts King should be 13 points"
    assert Card(
        "Diamonds", "K"
    ).points == 13, "Diamonds King should be 13 points"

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

    power_engine = CaboGameEngine(num_players=2, num_decks=1, silent=True)
    power_engine.setup_game()
    for card in power_engine.players_hands[0]:
        card.is_face_up = False
    for card in power_engine.players_hands[1]:
        card.is_face_up = False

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
                action.update(
                    agent.choose_power_action(obs, rank_idx, agent_id=pid)
                )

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


def run_stability_and_stopping_experiments(num_trials: int = 40) -> None:
    """Tests multi-deck/custom-rank tally stability
    and eternal-game stopping rules."""
    print("\n=== 2. Multi-Deck & Custom-Rank Tally Stability ===")
    deck_configs = [1, 2, 5, 10]
    mean_scores = []
    std_scores = []
    mean_turns = []
    std_turns = []

    for n_decks in deck_configs:
        trial_results = [
            simulate_headless_game(num_decks=n_decks)
            for _ in range(num_trials)
        ]
        trial_means = [r["mean_score"] for r in trial_results]
        trial_turns = [r["turns"] for r in trial_results]

        m_score = float(np.mean(trial_means))
        s_score = float(np.std(trial_means))
        m_turns = float(np.mean(trial_turns))
        s_turns = float(np.std(trial_turns))

        mean_scores.append(m_score)
        std_scores.append(s_score)
        mean_turns.append(m_turns)
        std_turns.append(s_turns)
        print(
            f"  num_decks={n_decks:2d} ({num_trials} games): "
            f"mean_score={m_score:.2f}, std={s_score:.2f} | "
            f"avg_turns={m_turns:.1f}, turn_std={s_turns:.1f}"
        )

    low_heavy_counts = np.array(
        [8, 8, 8, 8, 3, 3, 3, 2, 2, 2, 1, 1, 1], dtype=np.int64
    )
    custom_means = [
        simulate_headless_game(
            num_decks=1, custom_base_counts=low_heavy_counts
        )["mean_score"]
        for _ in range(num_trials)
    ]
    print(
        f"  custom low-rank skew (1 deck, {num_trials} games): "
        f"mean_score={np.mean(custom_means):.2f}, "
        f"std={np.std(custom_means):.2f}"
    )

    print("\n=== 3. Eternal-Game Stopping Condition Checks ===")
    strict_thresh_results = [
        simulate_headless_game(
            num_decks=1, cabo_threshold=-10.0, max_turns=200
        )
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
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.2))

        ax1.errorbar(
            deck_configs, mean_scores, yerr=std_scores, fmt="-o", capsize=4
        )
        ax1.set_title("Mean Hand Score Across Deck Sizes")
        ax1.set_xlabel("Deck Size")
        ax1.set_ylabel("Mean Final Score")
        ax1.set_xlim(0.5, 10.5)
        ax1.set_ylim(0, 25)
        ax1.grid(True, alpha=0.3)

        ax2.errorbar(
            deck_configs, mean_turns, yerr=std_turns, fmt="-o", capsize=4
        )
        ax2.set_title("Game Length Across Deck Sizes")
        ax2.set_xlabel("Deck Size")
        ax2.set_ylabel("Turns to Finish")
        ax2.set_xlim(0.5, 10.5)
        ax2.set_ylim(bottom=0)
        ax2.grid(True, alpha=0.3)

        fig.tight_layout()
        out_png = "cabo_stability_chart.png"
        fig.savefig(out_png, dpi=150)
        plt.close(fig)
        print(f"  Saved chart to {out_png}")


def run_threshold_sweep(
    thresholds: list[float] | None = None,
    num_trials: int = 40,
) -> None:
    """Plot mean final score and turns to finish with external reference anchors."""
    if thresholds is None:
        thresholds = [5.0, 10.0, 15.0, 20.0, 25.0]

    print("\n=== 4. Cabo Threshold Sweep ===")
    avg_scores: list[float] = []
    std_scores: list[float] = []
    avg_turns: list[float] = []

    for thresh in thresholds:
        runs = [
            simulate_headless_game(num_decks=1, cabo_threshold=thresh)
            for _ in range(num_trials)
        ]
        scores = [r["mean_score"] for r in runs]
        turns = [r["turns"] for r in runs]
        avg_scores.append(float(np.mean(scores)))
        std_scores.append(float(np.std(scores)))
        avg_turns.append(float(np.mean(turns)))
        print(
            f"  threshold={thresh:4.1f}: mean_score={np.mean(scores):.2f}, "
            f"std={np.std(scores):.2f}, avg_turns={np.mean(turns):.1f}"
        )

    # Analytical baseline: expected points of an unoptimized 4-card draw from a
    # standard 52-card Cabo deck (336 total points / 52 cards * 4 cards).
    random_4card_baseline = 4.0 * (336.0 / 52.0)

    if plt is not None:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 4.5))

        ax1.errorbar(
            thresholds,
            avg_scores,
            yerr=std_scores,
            fmt="-o",
            capsize=4,
            label="Simulated Mean Score",
        )
        ax1.axhline(
            random_4card_baseline,
            linestyle=":",
            color="crimson",
            linewidth=1.5,
            label=f"Random 4-Card Baseline ({random_4card_baseline:.2f} pts)",
        )
        ax1.axvline(
            15.0,
            linestyle="--",
            color="gray",
            label="Selected Threshold (15.0)",
        )
        ax1.set_title("Mean Final Score vs. Cabo Threshold")
        ax1.set_xlabel("Cabo Threshold")
        ax1.set_ylabel("Mean Final Score (Points)")
        ax1.set_ylim(0, 32)
        ax1.grid(True, alpha=0.3)
        ax1.legend(loc="lower right", fontsize=8.5)

        ax2.plot(thresholds, avg_turns, "-o", label="Simulated Avg Turns")
        ax2.axhspan(
            16,
            24,
            color="seagreen",
            alpha=0.15,
            label="Target Pacing (8-12 turns/player)",
        )
        ax2.axvline(
            15.0,
            linestyle="--",
            color="gray",
            label="Selected Threshold (15.0)",
        )
        ax2.set_title("Turns to Finish vs. Cabo Threshold")
        ax2.set_xlabel("Cabo Threshold")
        ax2.set_ylabel("Total Turns to Finish (2 Players)")
        ax2.set_ylim(bottom=0)
        ax2.grid(True, alpha=0.3)
        ax2.legend(loc="upper right", fontsize=8.5)

        fig.tight_layout()
        out_png = "cabo_threshold_sweep.png"
        fig.savefig(out_png, dpi=150)
        plt.close(fig)
        print(f"  Saved chart to {out_png}")


if __name__ == "__main__":
    run_sanity_checks()
    run_stability_and_stopping_experiments(num_trials=40)
    run_threshold_sweep(num_trials=40)