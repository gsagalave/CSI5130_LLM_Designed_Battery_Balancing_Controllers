# LLM-Assisted Battery Balancing Controller Tuning in Simulink

CSI-4130/5130 Artificial Intelligence - Course Project (Fall 2026)
Author: Gaurav Agalave

Status: Simulation pilot completed; report and presentation prepared. The
[recorded presentation and demo are available on YouTube](https://youtu.be/r28ISETP2zA).

Current scope: Simulink is the evaluation model. A Python demo wrapper exists
in `twin/simulator.py`, but it reuses nearby cached results or falls back to a
heuristic estimate; it is not a physics-based, Simulink-validated digital
twin. The proposed validated Python twin remains deferred. Sections 4–10 below
describe the original proposal, not completed features. See the final report
for the as-built scope and limitations.

### Current implementation and results

- Implemented API path: `optimizer.openrouter` makes bounded OpenRouter
  Responses API requests, validates proposed controller parameters, and is
  wired into `optimizer.loop` for MATLAB/Simulink feedback rounds. Gemini
  support uses the same bounded proposal contract and loop. Both clients have
  offline mocked tests. On November 30, 2026, each provider completed one
  live proposal and a 0.002-second Simulink smoke test without reported
  warnings. These short tests demonstrate integration, not controller
  performance; their records are in the local session, not this repository.
  The historical held-out results remain unreproducible because
  their raw records are absent. Parameter mode tunes a fixed controller;
  structured-design mode also accepts restricted LLM-proposed rules. Neither
  changes the control hardware.
- In the matched 0.5-second scenario `[0.90, 0.78, 0.86, 0.81]`, the
  original threshold rule ended at 3.4146 percentage points of SOC spread
  and did not reach 1%; NNLS ended at 0.0113 percentage points and sustained
  the 1% threshold from 0.04055 s. All four live-proposed candidates sustained
  1% within the interval. See the report for their results, SOC-drop
  trade-offs, and limitations. Baseline metrics and hashes are archived in
  [`report/live_runs/matched_baselines_05s`](report/live_runs/matched_baselines_05s);
  full MATLAB outputs remain in the local session workspace.
- The frozen 300 A/unit-SOC, 3 A requested-current proposal reached 1% SOC
  spread at 0.040054 s and 0.039713 s in the two held-out simulations. Its
  reported final-spread values were 0.00608 and 0.00427, versus 0.01152 and
  0.00856 for NNLS. Its reported mean SOC drops were 1.23651 and 0.87316
  points, versus 0.54009 and 0.62380 for NNLS. It had one warning in the first case
  and none in the second; NNLS had none in either. These are two individual
  simulation results, not evidence of generalization, physical safety, or
  energy savings. The evaluator stores SOC differences as fractions, while
  the summary's displayed scaling needs verification; raw run records are not
  present in this checkout.
- [Final report (PDF)](report/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers.pdf) |
  [Editable report](report/final_report.md) |
  [Oakland-themed presentation](presentation/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers.pptx) |
  [Recorded presentation and demo (YouTube)](https://youtu.be/r28ISETP2zA) |
  [Silent demo video](demo/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers%20-%20Silent%20Demo.mp4) |
  [Slide-by-slide speaker script](demo/speaker_script.md) |
  [Recording guide](demo/recording_guide.md).
  To replay the reported values (not to run a simulation), use
  `python demo\show_results.py`. Regenerate the PDF and slides with
  `python report\generate_deliverables.py`. Regenerate the Oakland-themed
  deck from its template with
  `python report\generate_deliverables.py --oakland-presentation` and the
  ECE-style report with `python report\generate_deliverables.py --ece-report`.
  Regeneration overwrites the corresponding generated file, including any
  manual PowerPoint edits.
- Instructor permission to combine the course work has been received.
  The validated Python twin, hardware validation, energy/heat metrics, and
  broader evaluation are not completed. The silent demo replays saved results
  rather than performing a live API call or simulation. The recorded
  presentation and demo are linked above.
- To rebuild the documents and slides, install `matplotlib`, `python-pptx`,
  and `reportlab`, then run `python report\generate_deliverables.py`.

---

## 1. Real-World Problem

Battery packs in electric vehicles and grid storage are made of many lithium-ion cells connected in series. Over time, the cells drift apart in charge because of small differences in manufacturing, temperature and aging. The pack can only be used until its weakest cell runs out: charging stops when the fullest cell is full, and discharging stops when the emptiest cell is empty. Because of this, imbalance:

- reduces usable capacity and driving range,
- makes some cells wear out faster, which shortens pack life,
- increases safety risks such as overcharging and overheating.

Balancing controllers fix this by moving energy between cells, but designing them takes a lot of manual work and involves trade-offs. I saw this directly in my ECE 5640 project:

| What I found in my earlier project | Why it matters |
| --- | --- |
| The simple rule-based controller never finished balancing, because it kept switching on and off around its threshold | Simple rules can fail |
| The NNLS controller balanced faster and produced 67% less heat in the cells, but lost more total energy (7,288 J vs 5,759 J) | Better methods still trade one goal against another |
| Controller settings (gain, current limit, threshold, converter efficiency) were picked by hand | Tuning takes expert time |
| Only one scenario was tested (4 cells, one starting condition) | We don't know if the controllers work in other situations |
| The Simulink model was too slow to run many times | Testing many designs is not practical |

In industry, the balancing controller has to be redesigned and retuned by specialists for every new battery pack or vehicle.

## 2. Research Question

Can a large language model (LLM), working in a loop with a battery simulator, design balancing controllers that perform better than expert-designed ones in speed, energy efficiency and cell stress, and explain its designs in a way engineers can understand?

## 3. Related Work

LLMs as optimizers and code writers. OPRO [1] showed that an LLM can improve solutions by looking at a scored list of past attempts. Eureka [2] and FunSearch [3] showed that an LLM can write code, test it with an evaluator, and improve it from the results. ReAct [4] and Reflexion [5] showed how LLM agents can use tools and learn from their own mistakes.

LLMs for control design. Bosio and Mueller [6] used LLM-guided search to write and evolve controllers as Python programs, tested in simulation on classic tasks such as pendulum swing-up. ControlAgent [7] and AgenticControl [8] use teams of LLM agents to tune controllers, mostly for simpler or linear systems. Cui et al. [9] and PE-GPT [10] apply LLMs to power electronics design. Purnananda et al. [11] use an LLM in an evolutionary loop to write Python policies for EV charging and vehicle-to-grid, tested in a simulator. They argue that reinforcement learning produces black-box policies that are hard to audit, while LLM-written policies are short and readable, and their best policies discovered behaviors such as hysteresis without being told to. Their work controls whole batteries, not the balance between cells.

LLMs in battery research. A recent review of LLMs in battery research [12] found that LLM work in battery management focuses on state estimation, safety warnings and charging optimization, and does not cover cell balancing. The review also describes LLM use in battery management as still limited. The closest examples it describes are an LLM that repeatedly improved a machine learning model for battery health prediction, and an LLM connected to battery physics models through an API, which is similar to the BMS Copilot in this project.

Battery cell balancing. Classical approaches include NNLS optimization [13] and model predictive control [14], [15]. Deep reinforcement learning has been applied to passive balancing with switched shunt resistors [16] and to active balancing [17]. The closest work to this project is Tavakol-Moghaddam and Boroushaki [17], who use multi-agent reinforcement learning for active balancing, treating each cell as an agent that controls its own DC-DC converter. Neural networks have also been used to choose balancing resistors in passive balancing [18]. None of these use LLMs, and the reinforcement learning controllers are neural networks that are hard for engineers to read and check.

Gap. I did not find any work that uses LLMs to design battery cell balancing controllers, checks them against a detailed circuit-level model, or studies the trade-offs between balancing speed, energy loss and heat. This project aims to fill that gap, producing controllers as short, readable programs.

## 4. Proposed Method

```
            +----------------------------+
  User ---> |  BMS Copilot (LLM agent)   |  <-- demo / explanation layer
            +-------------+--------------+
                          | tool calls
     +--------------------+---------------------+
     v                                          v
 Fast Python Simulator  <---- test design ----  LLM Controller Designer
 (checked against the                          (proposes and improves
  Simulink model)       ---- results back ---->  controllers)
     |
     v
 Final check of the best controllers in the full Simulink model
```

1. Fast Python simulator. I will build a simplified Python version of my Simulink battery model. It will be checked against the Simulink results (balancing time, energy loss, cell currents) so I can trust it. It ignores individual switching pulses and models only average currents, so each simulation should take well under a second instead of minutes. This makes it practical to test thousands of designs.
2. LLM controller designer (main contribution). This works in two modes:
   - Tuning mode: the LLM sees a list of settings it has tried and how well each one scored, and suggests better settings. This follows the OPRO method.
   - Code mode: the LLM writes a complete balancing controller in Python. The simulator tests it and sends back the results (balancing time, energy loss, cell heat, whether it finished, whether it broke any limits). The LLM uses this feedback to improve the next version. This follows Eureka, FunSearch, Bosio and Mueller, and Purnananda et al.
   - Safety check: every controller the LLM writes is limited to safe current values, and any controller that breaks battery limits is rejected and recorded.
3. BMS Copilot (demo). A chat assistant that can run simulations, compare results and make plots. It answers questions like "Why did the rule-based controller never finish balancing?" using real simulation results instead of guessing. This follows the ReAct method.
4. Final check. The best controllers designed by the LLM will be run in the original Simulink model to confirm the results.

## 5. Baselines (what I compare against)

- Rule-based controller (from my earlier project)
- NNLS optimal controller (from my earlier project; Turksoy and Teke, 2023)
- Random search and Bayesian optimization (Optuna), given the same number of simulations as the LLM
- Optional: a reinforcement learning agent (PPO), following prior reinforcement learning work on balancing [16], [17]

## 6. Data

- Simulation data created with the Python simulator and the Simulink model, covering:
  - different pack sizes (4, 8 and 12 cells)
  - random starting charge levels
  - cells with different capacity and internal resistance
  - with and without a load on the pack
- The scenarios used to design controllers are kept separate from the scenarios used to test them, so I can check whether the controllers work in new situations.
- A set of about 30-50 test questions with known answers, taken from simulations, to evaluate the Copilot.

## 7. Evaluation Plan

Numbers I will measure:
- Balancing time, total energy lost, heat in the cells, cell current, and how often balancing finishes successfully
- Trade-off plots comparing all methods across these goals
- How quickly each method finds a good controller (performance vs. number of simulations)
- How well the controllers work on new pack sizes and conditions
- How closely the Python simulator matches the Simulink model
- Effect of design choices: giving the LLM physics background or not, number of feedback rounds, tuning mode vs. code mode
- Comparison of several LLMs through OpenRouter (for example GPT, Claude, Gemini and an open-source model)
- Copilot: answer accuracy, how often it makes things up, response time and API cost

Things I will look at closely:
- What strategies the LLM came up with and whether they make physical sense
- Examples of how the LLM fixed failed designs (for example, the on/off switching problem)

## 8. How This Fits the Course Paths

| Course path | How this project covers it |
| --- | --- |
| Application development with LLM APIs | Yes - LLM controller designer and BMS Copilot |
| Comprehensive model evaluation | Yes - comparing several LLMs, prompt choices, and classical optimization methods |
| Novel algorithm development | Partly - LLMs have already been used to write and tune controllers for classic control tasks, power electronics and EV charging (see Related Work). To my knowledge, they have not been applied to battery cell balancing, or checked against a detailed Simulink model with trade-offs between speed, energy loss and heat. |
| Model fine-tuning | Future work |

## 9. Timeline

| Dates | Milestone |
| --- | --- |
| Oct 27 - Nov 3 | Set up repository; build Python simulator; check it against Simulink |
| Nov 4 - 10 | Build the LLM design loop (both modes); set up Optuna and random search |
| Nov 11 - 17 | Run main experiments, trade-off analysis, and LLM comparison |
| Nov 18 - 24 | Test on new scenarios, confirm best designs in Simulink, build Copilot demo |
| Nov 25 - 30 | Final report (PDF), video presentation, demo practice |

## 10. Repository Structure (planned)

```
simulink/    # Working copy of the battery balancing Simulink model
optimizer/   # LLM controller designer (both modes) and safety check
baselines/   # Rule-based, NNLS, random search, Optuna (and PPO)
agent/       # BMS Copilot tools and user interface
eval/        # Test scenarios, metrics, experiment scripts, results
report/      # Final report (PDF)
README.md
```

## 11. How to Run

In MATLAB R2024b with Simulink and Simscape Electrical, set the current
folder to the repository root, then run:

```matlab
addpath(fullfile(pwd, 'simulink'));
open_system('Battery_Balancing_CSI5130');
```

The path addition lasts for the current MATLAB session. The model is a
working copy of the ECE 5640 model credited below.

For the presentation demo, run `python demo\show_results.py` from the
repository root. This is an offline replay of summary values; it does not run
MATLAB or generate new simulation data.

### OpenRouter API and MATLAB feedback loop

The project includes a Python-standard-library OpenRouter client and a bounded
LLM-to-Simulink loop. Create an API key at
[OpenRouter](https://openrouter.ai/keys), check current model availability and
pricing, and enter the key in PowerShell without putting it in source control:

```powershell
$env:OPENROUTER_API_KEY = (Get-Credential -UserName 'OpenRouter' -Message 'Enter your API key as the password').GetNetworkCredential().Password
```

To request one candidate without running MATLAB:

```powershell
python -m optimizer.openrouter --output eval\proposal_001.json
```

For iterative proposals evaluated by MATLAB/Simulink, use a new output folder:

```powershell
python -m optimizer.loop --rounds 1 --stop-time 0.002 --output-dir eval\openrouter_smoke
```

The loop supports 1–10 rounds and stop times up to 0.5 seconds. It requires
MATLAB R2024b with Simulink/Simscape Electrical, the MATLAB Engine for Python,
and the local model. The client requests
`nvidia/nemotron-3-ultra-550b-a55b:free`, validates candidate fields and numeric
bounds, and records the actual model and response metadata. Availability and
rate limits can change; there is no fallback to a paid model.

The prompt sends a fixed controller description and, in later rounds,
aggregate numeric simulation metrics; it does not send the model or source
files. Do not provide proprietary or sensitive results. The API key remains
in the process environment and is not written to run records. Remove it when
finished:

```powershell
Remove-Item Env:\OPENROUTER_API_KEY
```

Run the offline client tests with
`python -m unittest discover -s tests -p test_openrouter.py`; these mock HTTP
responses and do not require a key or contact OpenRouter. The historical
two-case results and their raw records remain separate from the live smoke
tests described above.

### Google Gemini API and MATLAB feedback loop

The Gemini client uses the Gemini Developer API REST endpoint and Python's
standard library; no Google SDK dependency is required. Set `GEMINI_API_KEY`
(or `GOOGLE_API_KEY`) in the process environment. The default model is
`gemini-3.5-flash-lite` and is currently fixed in the client. Verify the
model's current availability, pricing, and data terms in Google AI Studio
before running. Free-tier content may be used by Google to improve its
products.

The loop sends only the fixed controller description and bounded aggregate
simulation metrics, not the Simulink model or source files. A live Gemini run
requires explicit billing and data-sharing confirmations:

```powershell
python -m optimizer.loop --provider gemini --rounds 1 --stop-time 0.002 --output-dir eval\gemini_smoke --confirm-google-billing --consent-google-data
```

Use a new output directory for each run. The same MATLAB, Simulink, and
MATLAB Engine prerequisites as the OpenRouter loop apply. Provider, model
metadata, proposal, simulation output, and metrics are recorded in the run
folder. To run both providers for a comparison, use separate output folders
and check each provider's pricing and data terms independently.

### Structured control-law proposals

`optimizer.design_loop` requests one structured control law from either
provider, validates the proposal, renders a MATLAB Function locally, and
evaluates it in a copy of the Simulink model. The original model is not
modified. The generated controller outputs four nonnegative current requests,
each bounded by the proposed cap; this is not a measured-current or hardware
safety guarantee.

The expression language supports per-cell SOC, mean/minimum/maximum SOC,
gain, bounded numeric literals, arithmetic, comparisons, and min/max/abs.
It can express different stateless control laws, but not iterative solvers
such as NNLS, controllers with state, or arbitrary MATLAB code. The provider
does not receive model source code. As with parameter tuning, review the
provider's data terms and charges before sending a request.

```powershell
python -m optimizer.design_loop --provider gemini --stop-time 0.002 --output-dir eval\gemini_design --confirm-google-billing --consent-google-data
python -m optimizer.design_loop --provider openrouter --stop-time 0.002 --output-dir eval\openrouter_design
```

Each command needs a new output directory and saves the proposal, rendered
controller, model copy, simulation output, and metrics there. A 0.002-second
run is an integration smoke test, not a performance comparison. Use the same
initial conditions and simulation duration when comparing controllers.
An optional `--reference minimum` requires the expression to use minimum SOC
and not mean SOC; `--reference mean` does the reverse. This can encourage
different designs, but does not guarantee their outputs or performance differ.
To repeat the exact saved proposal without another API request, use for example
`python -m optimizer.design_loop --design-file eval\gemini_design\round_001.json --stop-time 0.5 --output-dir eval\gemini_design_repeat`.
Live mean-reference and minimum-reference proposals have been simulated for
0.002 seconds in copied models. After an interrupted attempt, a 0.5-second
replay of the Gemini mean-reference proposal completed with final fractional SOC
spread 0.00783925 and five solver warnings; the minimum-reference OpenRouter
proposal completed 0.5 seconds with fractional SOC spread 0.000999707 and
no recorded warnings. These runs are not the historical held-out results.
Proposal and metric records for the new experiments are archived in
`report/live_runs`; the large MATLAB time-series files remain in the local
session workspace and are not included in the repository.

### Comparison Baselines

Three classical baselines are available for comparison against the LLM approach. All require MATLAB R2024b with Simulink/Simscape and use the same manifest/JSON output format.

#### Random Search

Random sampling of gain and max_current parameters, evaluated in Simulink. Provides a statistical baseline—useful to show LLM efficiency relative to uninformed search.

```powershell
.\.venv\Scripts\python.exe -m optimizer.random_search `
  --stop-time 0.5 `
  --output-dir eval\random_search_baseline `
  --num-trials 20
```

Arguments:
- `--num-trials`: Number of random parameter samples (default: 10)
- `--seed`: Optional random seed for reproducibility
- `--soc`: Optional initial SOC fractions (default: random)
- `--split`: Choose `design` or `held-out` scenarios (default: `design`)
- `--selection`: Path to frozen design selection for held-out evaluation

Output: JSON files for each trial in the specified directory, plus `manifest.json` with summary and status.

#### Bayesian Optimization (Optuna)

Tree-structured Parzen Estimator (TPE) sampler from Optuna, a classical Bayesian approach. Demonstrates how a standard ML optimization library performs on the same task.

First, ensure Optuna is installed:

```powershell
.\.venv\Scripts\python.exe -m pip install optuna
```

Then run:

```powershell
.\.venv\Scripts\python.exe -m optimizer.optuna_search `
  --stop-time 0.5 `
  --output-dir eval\optuna_baseline `
  --num-trials 20
```

Arguments:
- `--num-trials`: Number of optimization trials (default: 20; recommend ≥10 for TPE effectiveness)
- `--soc`: Optional initial SOC fractions
- `--split`: Choose `design` or `held-out` (default: `design`)
- `--selection`: Path to frozen design selection for held-out evaluation

Output: Same manifest format as random search, plus Optuna's internal study data. Best trial and objective value are recorded.

#### Comparison Usage

All three methods (Random, Bayesian, LLM) can be evaluated on the same held-out scenarios to compare convergence and final performance:

```powershell
# 1. Create a frozen design selection (from a training run)
python -c "import json; json.dump({'selected_candidate': {'gain_amps_per_soc': 300, 'max_current_amps': 3}, 'simulink_model_sha256': '...', 'evaluator_sha256': '...'}, open('eval/selection.json', 'w'))"

# 2. Run random search on held-out
.\.venv\Scripts\python.exe -m optimizer.random_search `
  --stop-time 0.5 --output-dir eval\random_heldout `
  --num-trials 20 --split held-out --selection eval/selection.json

# 3. Run Bayesian on held-out
.\.venv\Scripts\python.exe -m optimizer.optuna_search `
  --stop-time 0.5 --output-dir eval\optuna_heldout `
  --num-trials 20 --split held-out --selection eval/selection.json

# 4. Run LLM on same selection (via GUI or command line)
```

Then compare metrics (balancing time, energy loss, final SOC spread) across all three methods.

### Automated Simulink tuning loop (experimental)

The loop starts its own MATLAB Engine session and uses the copied model.
For MATLAB R2024b, use Python 3.10–3.12 and install the matching Engine:

```powershell
python -m pip install -r requirements.txt
```

Set the key as above, then for a short two-round preflight run:

```powershell
python -m optimizer.loop --rounds 2 --stop-time 0.002 --output-dir eval\loop_preflight
Remove-Item Env:\OPENROUTER_API_KEY
```

Each round requests parameters, runs Simulink, and sends the previous rounds'
bounded numeric feedback in the next request. The output directory must not
already exist. It contains a manifest, each request/response and result, and
the raw simulation output. The loop stops and records an error if a proposal
or simulation fails. It uses the original four-cell SOC scenario only.

The 0.002 s run is a wiring preflight, **not** a balancing-performance
comparison. Longer runs up to 0.5 s may take many minutes per round. SOC is
logged at full resolution; command and current outputs are decimated by 100,
so those current samples cannot establish peaks, ripple, or heat. The
application is for simulation research, not hardware control.

On Windows, the loop waits up to 60 seconds for its private MATLAB process
to exit and reports a cleanup failure if it does not. It does not terminate
other MATLAB sessions or discard unsaved model changes.

To repeat the rule-based and NNLS baselines with the same initial SOC and
evaluator settings as the live candidates, run from the repository root in
PowerShell. The output MAT files must not already exist:

```powershell
matlab -batch "addpath('simulink'); disp(csi_evaluate_candidate(50,2.5,0.5,fullfile(pwd,'rule.mat'),'rule',[0.90 0.78 0.86 0.81]))"
matlab -batch "addpath('simulink'); disp(csi_evaluate_candidate(50,2.5,0.5,fullfile(pwd,'nnls.mat'),'nnls',[0.90 0.78 0.86 0.81]))"
```

Each command prints metrics and saves the full output; simulations may take
many minutes. Record the model and evaluator hashes when repeating the test.
The gain and cap recorded in baseline metrics belong to the inactive candidate
branch and do not tune the baseline controllers. The 1% crossing and final
spread are simulation observations, not evidence of hardware safety.

The historical held-out scenarios cannot be reproduced from the current
checkout: their protocol and raw run records are absent. They are separate
from the matched scenario above.

## 12. Relationship to Earlier Work

The Simulink battery model and the rule-based and NNLS controllers were built in ECE 5640 (Oakland University, 2026) by Gaurav Agalave, Martin Shoraji and Zhuocheng Han, under Dr. Jun Chen. Instructor permission to combine the course work has been received. The prior model and controllers are credited as prior work and reused for the simulation comparison.

New work for CSI-4130/5130: an experimental LLM-assisted parameter-proposal workflow and its pilot evaluation in Simulink. The current checkout does not contain the raw evaluation records or several modules referenced by earlier proposal text. The Python demo wrapper in `twin/simulator.py` is heuristic/cache-based, not a validated physics twin. The BMS Copilot, hardware safety validation, energy/heat evaluation, and broader search-baseline experiments remain incomplete.

## 13. Citations and Acknowledgements

LLMs as optimizers and agents

1. C. Yang, X. Wang, Y. Lu, H. Liu, Q. V. Le, D. Zhou, and X. Chen, "Large language models as optimizers," in *Proc. Int. Conf. Learning Representations (ICLR)*, 2024. arXiv:2309.03409. https://arxiv.org/abs/2309.03409
2. Y. J. Ma, W. Liang, G. Wang, D.-A. Huang, O. Bastani, D. Jayaraman, Y. Zhu, L. Fan, and A. Anandkumar, "Eureka: Human-level reward design via coding large language models," in *Proc. Int. Conf. Learning Representations (ICLR)*, 2024. arXiv:2310.12931. https://arxiv.org/abs/2310.12931
3. B. Romera-Paredes *et al.*, "Mathematical discoveries from program search with large language models," *Nature*, vol. 625, pp. 468-475, 2024. https://doi.org/10.1038/s41586-023-06924-6
4. S. Yao, J. Zhao, D. Yu, N. Du, I. Shafran, K. Narasimhan, and Y. Cao, "ReAct: Synergizing reasoning and acting in language models," in *Proc. Int. Conf. Learning Representations (ICLR)*, 2023. arXiv:2210.03629. https://arxiv.org/abs/2210.03629
5. N. Shinn, F. Cassano, A. Gopinath, K. Narasimhan, and S. Yao, "Reflexion: Language agents with verbal reinforcement learning," in *Advances in Neural Information Processing Systems (NeurIPS)*, vol. 36, pp. 8634-8652, 2023. arXiv:2303.11366. https://arxiv.org/abs/2303.11366

LLMs for control design

6. C. Bosio and M. W. Mueller, "Synthesizing interpretable control policies through large language model guided search," in *Proc. American Control Conference (ACC)*, 2025, pp. 583-590. arXiv:2410.05406. https://arxiv.org/abs/2410.05406
7. X. Guo, D. Keivan, U. Syed, L. Qin, H. Zhang, G. Dullerud, P. Seiler, and B. Hu, "ControlAgent: Automating control system design via novel integration of LLM agents and domain expertise," arXiv:2410.19811, 2024. https://arxiv.org/abs/2410.19811
8. M. Narimani and S. A. Emami, "AgenticControl: An automated control design framework using large language models," arXiv:2506.19160, 2025. https://arxiv.org/abs/2506.19160
9. C. Cui, J. Liu, J. Feng, P. Hui, A. M. Y. M. Ghias, and C. Zhang, "Large language models based multi-agent framework for objective oriented control design in power electronics," arXiv:2406.12628, 2024. https://arxiv.org/abs/2406.12628
10. F. Lin *et al.*, "PE-GPT: A physics-informed interactive large language model for power converter modulation design," in *Proc. IEEE Energy Conversion Congress and Exposition (ECCE)*, 2024, pp. 1744-1747. arXiv:2403.14059. https://arxiv.org/abs/2403.14059
11. V. Purnananda, B. Wruck, and M. Guo, "Evolving LLM-derived control policies for residential EV charging and vehicle-to-grid energy optimization," in *Proc. Genetic and Evolutionary Computation Conference Companion (GECCO '26 Companion)*, San Jose, Costa Rica, 2026, pp. 661-664. https://doi.org/10.1145/3795101.3805325

LLMs in battery research

12. J. Chen, Y. Wang, D. Guo, *et al.*, "Advancing battery research through large language models: A review," *The Innovation*, vol. 7, no. 2, Art. no. 101091, 2026 (published online Sep. 2025). https://doi.org/10.1016/j.xinn.2025.101091

Battery balancing control

13. A. Turksoy and A. Teke, "A fast and energy-efficient nonnegative least square-based optimal active battery balancing control strategy for electric vehicle applications," *Energy*, vol. 262, Part A, Art. no. 125409, 2023. https://doi.org/10.1016/j.energy.2022.125409
14. J. Chen, A. Behal, Z. Li, and C. Li, "Active battery cell balancing by real time model predictive control for extending electric vehicle driving range," *IEEE Trans. Autom. Sci. Eng.*, vol. 21, no. 3, pp. 4003-4015, Jul. 2024. https://doi.org/10.1109/TASE.2023.3291679
15. L. McCurlie, M. Preindl, and A. Emadi, "Fast model predictive control for redistributive lithium-ion battery balancing," *IEEE Trans. Ind. Electron.*, vol. 64, no. 2, pp. 1350-1357, Feb. 2017. https://doi.org/10.1109/TIE.2016.2611488
16. Y. Tavakol-Moghaddam, M. Boroushaki, and M. Astaneh, "Reinforcement learning for battery energy management: A new balancing approach for Li-ion battery packs," *Results in Engineering*, vol. 23, Art. no. 102532, 2024. https://doi.org/10.1016/j.rineng.2024.102532
17. Y. Tavakol-Moghaddam and M. Boroushaki, "A multi-agent reinforcement learning approach for continuous battery cell-level balancing," *Results in Engineering*, vol. 26, Art. no. 104898, 2025. https://doi.org/10.1016/j.rineng.2025.104898
18. T. Duraisamy and D. Kaliyaperumal, "Machine learning-based optimal cell balancing mechanism for electric vehicle battery management system," *IEEE Access*, vol. 9, pp. 132846-132861, 2021. https://doi.org/10.1109/ACCESS.2021.3115255

Earlier work

19. G. Agalave, M. Shoraji, and Z. Han, "ECE 5640 Battery Management System Final Project," Oakland University, 2026. (Unpublished course report.)

Tools and libraries (to be updated): MATLAB/Simulink/Simscape, MATLAB Engine API for Python, NumPy, SciPy, Optuna, OpenRouter API, Gradio/Streamlit.

Acknowledgements: Thanks to Martin Shoraji and Zhuocheng Han for their work on the original battery model, and to Dr. Jun Chen for the ECE 5640 project framework.

AI use: An AI assistant was used for brainstorming and drafting; all content was reviewed and edited by the author.
