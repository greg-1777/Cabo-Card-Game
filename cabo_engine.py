import random

import numpy as np

from cabo_ai import CaboObservation


class Card:
    def __init__(self, suit, value):
        self.suit = suit
        self.value = str(value)
        self.points = self.__calculate_points(suit, self.value)
        self.is_face_up = False

    def __calculate_points(self, suit, value):
        if value == "J" or value == "11":
            return 11
        elif value == "Q" or value == "12":
            return 12
        elif value == "K" or value == "13":
            return -1 if suit in ["Clubs", "Spades"] else 13
        elif value == "A" or value == "1":
            return 1
        try:
            v = int(value)
            return min(v, 10)
        except ValueError:
            return 10

    def __repr__(self):
        return f"{self.value}{self.suit[0]}"

    def display_name(self) -> str:
        suit_names = {
            "H": "Hearts",
            "D": "Diamonds",
            "C": "Clubs",
            "S": "Spades",
        }
        value_names = {
            "A": "Ace",
            "1": "Ace",
            "J": "Jack",
            "11": "Jack",
            "Q": "Queen",
            "12": "Queen",
            "K": "King",
            "13": "King",
        }
        full_suit = suit_names.get(self.suit[0].upper(), self.suit)
        full_val = value_names.get(self.value, self.value)
        return f"{full_val} of {full_suit} ({self}) [{self.points} pts]"


class Deck:
    def __init__(self, num_decks=1):
        self.num_decks = num_decks
        self.cards = []
        self.reset_and_shuffle()

    def reset_and_shuffle(self):
        suits = ["Hearts", "Diamonds", "Clubs", "Spades"]
        self.cards = []
        for _ in range(self.num_decks):
            for suit in suits:
                for val in range(1, 14):
                    self.cards.append(Card(suit, val))
        random.shuffle(self.cards)

    def draw(self):
        if not self.cards:
            return None
        return self.cards.pop()


class CaboGameEngine:
    def __init__(self, num_players=2, num_decks=1, silent=False):
        self.num_players = num_players
        self.silent = silent
        self.deck = Deck(num_decks=num_decks)
        self.discard_pile = []
        self.players_hands = {}
        self.current_player_index = 0
        self.cabo_caller = None
        self.turns_remaining_after_cabo_called = 0
        self.game_over = False
        self.turn_count = 0

    def log(self, message):
        if not self.silent:
            print(message)

    def setup_game(self):
        self.discard_pile = []
        self.players_hands = {}
        self.current_player_index = 0
        self.cabo_caller = None
        self.turns_remaining_after_cabo_called = 0
        self.game_over = False
        self.turn_count = 0
        self.deck.reset_and_shuffle()
        for player_id in range(self.num_players):
            player_hand = [self.deck.draw() for _ in range(4)]
            if len(player_hand) >= 2:
                player_hand[0].is_face_up = True
                player_hand[1].is_face_up = True
            self.players_hands[player_id] = player_hand

        first_discard_card = self.deck.draw()
        if first_discard_card:
            first_discard_card.is_face_up = True
            self.discard_pile.append(first_discard_card)

    def set_initial_peek(self, player_id: int, indices: list[int]) -> None:
        """Sets which two starting hand slots are face-up
        for player_id."""
        hand = self.players_hands.get(player_id, [])
        for card in hand:
            card.is_face_up = False
        for idx in indices:
            if 0 <= idx < len(hand):
                hand[idx].is_face_up = True

    def get_top_discard_card(self):
        if not self.discard_pile:
            return None
        return self.discard_pile[-1]

    def _is_power_card(self, card) -> bool:
        return self._card_to_rank_index(card) in (6, 7, 8, 9, 10, 11)  # 7..Q

    def execute_turn(
        self,
        player_id,
        action_type,
        hand_index=None,
        use_power=False,
        discard_drawn=False,
        target_own_index=None,
        target_opp_id=None,
        target_opp_index=None,
    ):
        self.turn_count += 1

        if action_type == "call_cabo":
            if self.cabo_caller is None:
                self.cabo_caller = player_id
                self.turns_remaining_after_cabo_called = self.num_players - 1
                msg = f"Player {player_id + 1} has called CABO!"
                self.log(msg)
                return msg
            action_type = "draw_deck"

        if action_type == "draw_deck":
            drawn_card = self.deck.draw()
            if drawn_card is None:
                if self.cabo_caller is None:
                    self.game_over = True
                return "Deck is empty"

            hand = self.players_hands[player_id]
            rank_idx = self._card_to_rank_index(drawn_card)

            # Option B: Discard drawn power card (7..Q)
            # to activate its power
            if use_power and self._is_power_card(drawn_card):
                drawn_card.is_face_up = True
                self.discard_pile.append(drawn_card)
                self._resolve_card_power(
                    player_id=player_id,
                    rank_idx=rank_idx,
                    target_own_index=target_own_index,
                    target_opp_id=target_opp_id,
                    target_opp_index=target_opp_index,
                )
            
            # Option C: Discard drawn card directly without swapping
            elif discard_drawn:
                drawn_card.is_face_up = True
                self.discard_pile.append(drawn_card)
                self.log(f"Player {player_id + 1} discarded {drawn_card}.")
            
            # Option A: Swap drawn card into hand slot
            # (no power triggered)
            elif hand_index is not None and 0 <= hand_index < len(hand):
                old_card = hand[hand_index]
                old_card.is_face_up = True
                self.discard_pile.append(old_card)

                drawn_card.is_face_up = False
                hand[hand_index] = drawn_card
            else:
                drawn_card.is_face_up = True
                self.discard_pile.append(drawn_card)

        elif action_type == "draw_discard":
            if not self.discard_pile:
                return "Discard pile is empty. Cannot draw from it."
            taken_card = self.discard_pile.pop()
            hand = self.players_hands[player_id]
            if hand_index is not None and 0 <= hand_index < len(hand):
                old_card = hand[hand_index]
                old_card.is_face_up = True
                self.discard_pile.append(old_card)

                taken_card.is_face_up = False
                hand[hand_index] = taken_card
            else:
                taken_card.is_face_up = True
                self.discard_pile.append(taken_card)

        if self.cabo_caller is not None and player_id != self.cabo_caller:
            self.turns_remaining_after_cabo_called -= 1
            if self.turns_remaining_after_cabo_called <= 0:
                self.game_over = True

    def _resolve_card_power(
        self,
        player_id: int,
        rank_idx: int,
        target_own_index: int | None = None,
        target_opp_id: int | None = None,
        target_opp_index: int | None = None,
    ) -> None:
        own_hand = self.players_hands.get(player_id, [])
        opponents = [
            (pid, h)
            for pid, h in self.players_hands.items()
            if pid != player_id and len(h) > 0
        ]

        # 7 or 8 -> Peek own card
        if rank_idx in (6, 7) and own_hand:
            idx = (
                target_own_index
                if target_own_index is not None
                and 0 <= target_own_index < len(own_hand)
                else next(
                    (i for i, c in enumerate(own_hand) if not c.is_face_up), 0
                )
            )
            own_hand[idx].is_face_up = True
            self.log(
                f"Player {player_id + 1} used Peek on own slot [{idx}]:"
                f" {own_hand[idx]}"
            )

        # 9 or 10 -> Spy opponent card
        elif rank_idx in (8, 9) and opponents:
            valid_opps = dict(opponents)
            opp_id = (
                target_opp_id
                if target_opp_id in valid_opps
                else opponents[0][0]
            )
            opp_hand = valid_opps[opp_id]
            opp_idx = (
                target_opp_index
                if target_opp_index is not None
                and 0 <= target_opp_index < len(opp_hand)
                else 0
            )
            opp_hand[opp_idx].is_face_up = True
            self.log(
                f"Player {player_id + 1} used Spy on P{opp_id + 1} slot"
                f" [{opp_idx}]: {opp_hand[opp_idx]}"
            )

        # J or Q -> Swap own slot with opponent slot
        elif rank_idx in (10, 11) and own_hand and opponents:
            valid_opps = dict(opponents)
            opp_id = (
                target_opp_id
                if target_opp_id in valid_opps
                else opponents[0][0]
            )
            opp_hand = valid_opps[opp_id]
            own_idx = (
                target_own_index
                if target_own_index is not None
                and 0 <= target_own_index < len(own_hand)
                else int(np.argmax([c.points for c in own_hand]))
            )
            opp_idx = (
                target_opp_index
                if target_opp_index is not None
                and 0 <= target_opp_index < len(opp_hand)
                else 0
            )
            own_hand[own_idx], opp_hand[opp_idx] = (
                opp_hand[opp_idx],
                own_hand[own_idx],
            )
            self.log(
                f"Player {player_id + 1} used Swap: own slot [{own_idx}] "
                f"<-> P{opp_id + 1} slot [{opp_idx}]"
            )

    def calculate_scores(self):
        scores = {}
        for player_id, hand in self.players_hands.items():
            for card in hand:
                card.is_face_up = True
            total_points = sum(card.points for card in hand)
            scores[player_id] = total_points
        return scores

    def _format_player_label(self, player_id):
        if player_id is None:
            return None
        role = "You" if player_id == 0 else "AI"
        return f"P{player_id + 1} ({role})"

    def get_game_results(self):
        scores = self.calculate_scores()
        winner_id = min(scores, key=scores.get)
        formatted_scores = {
            self._format_player_label(pid): score
            for pid, score in scores.items()
        }
        return {
            "winner": self._format_player_label(winner_id),
            "scores": formatted_scores,
            "total_turns": self.turn_count,
            "cabo_caller": self._format_player_label(self.cabo_caller),
        }

    def _card_to_rank_index(self, card) -> int:
        """Maps Card.value ('1'..'13' or 'A','J','Q','K')
        to rank index 0..12."""
        specials = {"A": 0, "J": 10, "Q": 11, "K": 12}
        if card.value in specials:
            return specials[card.value]
        try:
            v = int(card.value)
            return max(0, min(12, v - 1))
        except ValueError:
            return 0

    def get_observation(
        self, player_id: int, cabo_threshold: float = 15.0
    ) -> CaboObservation:
        base_rank_counts = np.full(13, 4, dtype=np.int64)
        hand = self.players_hands.get(player_id, [])

        known_hand = np.array(
            [
                self._card_to_rank_index(c) if c.is_face_up else -1
                for c in hand
            ],
            dtype=np.int64,
        )

        face_up_others = [
            self._card_to_rank_index(c)
            for pid, h in self.players_hands.items()
            if pid != player_id
            for c in h
            if c.is_face_up
        ]
        discard_ranks = [
            self._card_to_rank_index(c) for c in self.discard_pile
        ]
        public_ranks = np.array(
            face_up_others + discard_ranks, dtype=np.int64
        )

        top_card = self.get_top_discard_card()
        discard_top = (
            self._card_to_rank_index(top_card)
            if top_card is not None
            else None
        )

        opp_sizes = np.array(
            [
                len(h)
                for pid, h in self.players_hands.items()
                if pid != player_id
            ],
            dtype=np.int64,
        )

        return CaboObservation(
            base_rank_counts=base_rank_counts,
            num_decks=self.deck.num_decks,
            public_ranks=public_ranks,
            known_hand=known_hand,
            discard_top=discard_top,
            deck_remaining=len(self.deck.cards),
            opponent_hand_sizes=opp_sizes,
            cabo_threshold=cabo_threshold,
        )

    def apply_action(self, player_id: int, action: dict) -> None:
        action_type = action["type"]
        engine_action = (
            "draw_discard" if action_type == "take_discard" else action_type
        )
        self.execute_turn(
            player_id=player_id,
            action_type=engine_action,
            hand_index=action.get("replace_index"),
            use_power=action.get("use_power", False),
            discard_drawn=action.get("discard_drawn", False),
            target_own_index=action.get("target_own_index"),
            target_opp_id=action.get("target_opp_id"),
            target_opp_index=action.get("target_opp_index"),
        )
        if not self.game_over:
            self.current_player_index = (
                self.current_player_index + 1
            ) % self.num_players