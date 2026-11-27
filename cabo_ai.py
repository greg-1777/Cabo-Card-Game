from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray


@dataclass
class CaboObservation:
    """A dataclass of constants that the AI's calculations are based on.
    
    Attributes
    ----------
    base_rank_counts : NDArray
        Counts of each rank in a single standard deck.

    num_decks : int
        Number of card decks used in-game.

    public_ranks : NDArray
        Ranks of all publicly known cards.

    known_hand : NDArray
        The rank of known cards in the AI's hand.

    discard_top : int
        Rank of top card on discard pile.

    deck_remaining : int
        Number of cards remaining in draw pile.

    opponent_hand_sizes : NDArray
        Card counts in opponent hand(s).

    cabo_threshold : float
        The maximum expected hand score in which an AI would call Cabo.
        
    """
    base_rank_counts: NDArray[np.int64]
    num_decks: int = 1
    public_ranks: NDArray[np.int64] = field(
        default_factory=lambda: np.empty(0, dtype=np.int64)
    )
    known_hand: NDArray[np.int64] = field(
        default_factory=lambda: np.empty(0, dtype=np.int64)
    )
    discard_top: int | None = None
    deck_remaining: int = 0
    opponent_hand_sizes: NDArray[np.int64] = field(
        default_factory=lambda: np.empty(0, dtype=np.int64)
    )

    cabo_threshold: float = 16.0


class CaboEVAgent:
    """A class that defines the AI agent's methods.

    Attributes
    ----------
    ranks : NDArray
        An array of all possible card ranks.

    last_discard_taken_by_agent : int
        Value of the last card taken by the AI agent from the discard pile.

    recent_discards: list
        List of the agent's previous discards.

    """

    def __init__(self, ranks: NDArray[np.int64] | None = None) -> None:
        self.ranks: NDArray[np.int64] = (
            np.arange(13, dtype=np.int64) if ranks is None else ranks
        )
        self.last_discard_taken_by_agent: int | None = None
        self.recent_discards: list[int] = []

    def unseen_pmf(
        self, obs: CaboObservation
    ) -> tuple[NDArray[np.int64], NDArray[np.float64]]:
        """A class that defines the AI agent's methods.

        Attributes
        ----------
        ranks : NDArray
            An array of all possible card ranks.

        last_discard_taken_by_agent : int
            Value of the last card taken by the AI agent from the discard pile.

        recent_discards: list
            List of the agent's previous discards.

        """
        total_counts = obs.base_rank_counts * obs.num_decks

        # Count publicly seen cards (discard pile, face-up info, etc.)
        public_seen = np.bincount(
            np.clip(obs.public_ranks, 0, len(self.ranks) - 1),
            minlength=len(self.ranks),
        )

        # Count cards the AI has directly observed in its own hand
        valid_own = obs.known_hand[
            (obs.known_hand >= 0) & (obs.known_hand < len(self.ranks))
        ].astype(np.int64, copy=False)
        own_seen = np.bincount(valid_own, minlength=len(self.ranks))

        # Avoid negative counts if a custom observation omits history
        unseen_counts = np.maximum(0, total_counts - public_seen - own_seen)
        total_unseen = int(np.sum(unseen_counts))

        if total_unseen <= 0:
            # Fallback uniform distribution if counts are exhausted/unknown
            pmf = np.full(len(self.ranks), 1.0 / len(self.ranks),
                          dtype=np.float64)
            return unseen_counts, pmf

        pmf = unseen_counts.astype(np.float64) / float(total_unseen)
        return unseen_counts, pmf

    def expected_card_value(self, pmf: NDArray[np.float64]) -> float:
        """Computes the expected value of the unknown cards using the formula

                            E[X] = sum_r r * P(X = r).

        Parameters
        ----------
        pmf : NDArray
            Probability mass function of the card ranks.

        Returns
        -------
        float
            The expected value of the unknown cards.
        """
        return float(np.dot(self.ranks.astype(np.float64), pmf))

    def estimated_hand_values(
        self, obs: CaboObservation, ev_card: float
    ) -> NDArray[np.float64]:
        """Assigned the expected value to unknown cards in the AI's hand.

        Parameters
        ----------
        obs : CaboObservation
            Allows access to the constants defined in CaboObservation.

        ev_card : float
            The expected value of an unknown card in the AI's hand.

        Returns
        -------
        NDArray
            The AI's hand where the unknown cards have the expected value.

        """
        return np.where(
            obs.known_hand >= 0, obs.known_hand.astype(np.float64), ev_card
        )

    def expected_draw_gain(
        self, pmf: NDArray[np.float64], target_slot_val: float
    ) -> float:
        """Computes expected change in score from drawing and replacing a target card.

        Parameters
        ----------
        pmf : NDArray
            Probability mass function of the unknown cards.

        target_slot_val : float
            The card rank of the target slot.

        Returns
        -------
        float
            The expected change in score.

        """
        improvements = np.minimum(
            0.0, self.ranks.astype(np.float64) - target_slot_val
        )
        return float(np.dot(pmf, improvements))

    def choose_action(self, obs: CaboObservation) -> dict[str, Any]:
        """Decides whether the AI agent draws from a draw or discard pile or calls Cabo
        upon the start of its turn.

        Parameters
        ----------
        obs : CaboObservation
            Allows access to the constants defined in CaboObservation.

        Returns
        -------
        dict
            A dictionary defining the specific action of the AI agent.

        """
        _, pmf = self.unseen_pmf(obs)
        ev_card = self.expected_card_value(pmf)
        hand_est = self.estimated_hand_values(obs, ev_card)

        expected_total = float(np.sum(hand_est)) if hand_est.size > 0 else 0.0
        worst_idx = int(np.argmax(hand_est)) if hand_est.size > 0 else 0
        worst_val = (
            float(hand_est[worst_idx]) if hand_est.size > 0 else ev_card
        )

        # 1. Stopping rule
        effective_threshold = obs.cabo_threshold
        if obs.opponent_hand_sizes.size > 0:
            min_opp_size = float(np.min(obs.opponent_hand_sizes))
            if min_opp_size <= 2.0:
                effective_threshold -= 2.0
            elif min_opp_size >= 4.0:
                effective_threshold += 1.0

        if expected_total <= effective_threshold:
            return {"type": "call_cabo", "expected_total": expected_total}

        can_take_discard = (
            obs.discard_top is not None
            and hand_est.size > 0
            and obs.discard_top != self.last_discard_taken_by_agent
            and obs.discard_top not in self.recent_discards
        )
        # 2. Taking top of discard pile vs. drawing from deck
        discard_delta = (
            float(obs.discard_top) - worst_val
            if can_take_discard
            else float("inf")
        )
        draw_delta = self.expected_draw_gain(pmf, worst_val)

        if obs.deck_remaining <= 0:
            if can_take_discard and discard_delta < -1.5:
                self.last_discard_taken_by_agent = obs.discard_top
                self.recent_discards.append(obs.discard_top)
                if len(self.recent_discards) > 3:
                    self.recent_discards.pop(0)
                return {
                    "type": "take_discard",
                    "replace_index": worst_idx,
                    "expected_delta": discard_delta,
                }
            return {"type": "call_cabo", "expected_total": expected_total}

        if (
            can_take_discard
            and discard_delta < -1.5
            and discard_delta <= (draw_delta - 0.5)
        ):
            self.last_discard_taken_by_agent = obs.discard_top
            self.recent_discards.append(obs.discard_top)
            if len(self.recent_discards) > 3:
                self.recent_discards.pop(0)
            return {
                "type": "take_discard",
                "replace_index": worst_idx,
                "expected_delta": discard_delta,
            }

        self.last_discard_taken_by_agent = None
        if self.recent_discards:
            self.recent_discards.pop(0)
        return {
            "type": "draw_deck",
            "replace_index": worst_idx,
            "expected_delta": draw_delta,
        }

    def choose_power_action(
        self, obs: CaboObservation, drawn_rank_idx: int, agent_id: int = 1
    ) -> dict[str, Any]:
        """Decides whether the AI agent discards a power card or swaps it into its hand.

        Parameters
        ----------
        obs : CaboObservation
            Allows access to the constants defined in CaboObservation.

        Returns
        -------
        dict
            A dictionary defining the specific action of the AI agent.

        """
        _, pmf = self.unseen_pmf(obs)
        ev_card = self.expected_card_value(pmf)
        hand_est = self.estimated_hand_values(obs, ev_card)
        worst_idx = int(np.argmax(hand_est)) if hand_est.size > 0 else 0
        worst_val = (
            float(hand_est[worst_idx]) if hand_est.size > 0 else ev_card
        )

        opp_id = 0 if agent_id != 0 else 1
        unknown_slots = np.where(obs.known_hand < 0)[0]

        if drawn_rank_idx in (6, 7):
            if unknown_slots.size > 0 and worst_val <= 8.0:
                return {
                    "use_power": True,
                    "target_own_index": int(unknown_slots[0]),
                }
        elif drawn_rank_idx in (8, 9):
            if worst_val <= 7.0:
                return {
                    "use_power": True,
                    "target_opp_id": opp_id,
                    "target_opp_index": 0,
                }
        elif drawn_rank_idx in (10, 11) and worst_val >= 8.0:
            return {
                  "use_power": True,
                  "target_own_index": worst_idx,
                  "target_opp_id": opp_id,
                  "target_opp_index": 0,
              }

        return {"use_power": False, "replace_index": worst_idx}