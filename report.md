## Cabo Stopping Threshold & Heuristic Justification

Because *Cabo* is an informal commercial card game rather than a standardized academic benchmark, there is no published literature establishing optimal *Cabo*-calling thresholds. Instead, `cabo_threshold = 15.0` and the discard-draw margin (`delta < -1.5`) are anchored using first-principles analytical baselines and game-pacing constraints.

### Analytical Baselines
* **Random 4-Card Hand Baseline (`25.85` points):** A standard 52-card *Cabo* deck contains `336` total points (`1–12` across four suits for `312` points, two Black Kings at `-1` each for `-2`, and two Red Kings at `+13` each for `+26`), giving an expected card value of `336 / 52 ≈ 6.46` points and an unoptimized 4-card hand expectation of `4 × (336 / 52) ≈ 25.85` points.
* **Human Pacing Window (`16–24` total turns):** In a two-player round, `8–12` turns per player (`16–24` total turns) gives agents and human players enough room to gather hidden-card information and use power cards (`7–Q`) before calling *Cabo*, without dragging rounds out toward deck depletion (`66.0` turns in stress checks).
* **Discard vs. Blind Deck Threshold (`delta < -1.5`):** Taking the face-up top discard card yields a known immediate point change, whereas drawing blind from the deck preserves a free option to reject a bad draw and can grant a `7–Q` power card. Requiring `delta < -1.5` ensures the agent only takes a known discard card when the guaranteed point reduction outweighs the expected value and power-card utility of a blind deck draw.

### Sweep Results (`N = 40` per threshold)
![Cabo Threshold Sweep](cabo_threshold_sweep.png)

* **At `cabo_threshold = 15.0`:** Agents achieve a mean final score of `18.89 ± 4.44` points—well below the `25.85`-point unoptimized 4-card baseline—while averaging `21.3` total turns inside the `16–24` turn target band.
* **Higher thresholds (`20.0–25.0`):** End rounds too early (`4.8` and `2.5` average turns) with higher mean scores (`21.66` and `22.71` points) closer to the unoptimized baseline.
* **Lower thresholds (`5.0–10.0`):** Lower final scores (`13.35` and `14.97` points) at the cost of prolonged rounds (`61.4` and `43.0` average turns).