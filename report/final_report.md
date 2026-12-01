# LLM-Assisted Tuning of a Battery Cell-Balancing Controller

**A Simulink pilot study**  
Gaurav Agalave  
CSI-4130/5130 Artificial Intelligence — Fall 2026  
Oakland University

## Abstract

Battery-cell imbalance can limit the usable capacity of a series pack. This
project investigates LLM-assisted tuning and structured proposals for
interpretable cell-balancing controllers evaluated in a Simulink model.
Live Gemini and OpenRouter requests proposed parameter settings and
structured rules. Two 0.5-second parameter runs reached and sustained a 1%
SOC-spread threshold in one scenario. Two generated rules also completed
0.5-second runs and sustained the same threshold. Matching baseline runs
showed that NNLS reached the threshold while the original threshold rule did
not, within this simulated interval. These are exploratory observations, not
a broad performance or safety claim. A historical frozen
candidate (gain 300 A per unit SOC and a 3 A requested-current cap) was
compared with a nonnegative-least-squares (NNLS) baseline in two held-out
simulations. The project summary reports lower final SOC-spread values for the
candidate in both cases, alongside larger mean-SOC-drop values.
These pilot results show a trade-off,
not a general performance or safety claim. Only two held-out cases are
available in the current workspace, the raw run records are absent, and the
reported metric scaling needs reconciliation with the evaluator's fractional
SOC outputs.

## 1. Introduction

Cells connected in series do not always maintain the same state of charge
(SOC). If the pack is operated according to its weakest or fullest cell, this
imbalance can reduce the usable operating window. A balancing controller
redistributes charge, but its settings influence convergence and how much the
cells' average SOC changes.

This project asks: **Can LLM-assisted parameter tuning improve a readable
battery-balancing controller when candidate settings are evaluated in a
Simulink model?** The work is a small, simulation-only pilot. It reuses a four-cell Simulink
model and compares AI-proposed controllers with the original threshold rule
and NNLS in one matched scenario. The workflow can also propose bounded structured rules;
it does not operate hardware or establish that a design is safe for a real
battery. The intended beneficiaries are battery control researchers and
engineers who need to tune and inspect controller settings.

## 2. Related Work

Optimization by Prompting (OPRO) uses an LLM to propose candidates from
previous candidates and their objective values [1]. LLM-guided policy search
has also been studied for interpretable control policies [2]. These works
motivate a propose–evaluate–feedback loop, but do not by themselves validate
the loop for battery balancing. NNLS is a classical comparison method for
active battery balancing [3]. This project narrows the question to
LLM-assisted tuning of a fixed, transparent controller and evaluation in a
circuit-level Simulink model. A recent review characterizes LLM applications
in battery research as an emerging area [4].

## 3. Data and Experimental Design

The project uses simulation-generated signals from a four-cell Simulink
battery model; it does not use a separately collected field dataset. A
historical comparison describes two held-out initial-condition scenarios,
with the frozen candidate compared against NNLS. The summary does not include
the exact initial SOC vectors or raw time-series for these two runs. Those
records are not present in the current workspace snapshot, so the results
cannot be independently regenerated from the available files.

For the newer live-API experiments, both providers were tested on the same
initial SOC vector `[0.90, 0.78, 0.86, 0.81]` for 0.5 simulated seconds.
The same initial vector, duration, and evaluator settings were used for the
NNLS and original-rule baselines. Proposal and metric JSON records are
archived in `report/live_runs`; the large MATLAB time-series
files remain in the local session workspace and are not part of the repository.

The model and earlier NNLS controller were created for ECE 5640 and are
credited in the acknowledgements. Permission to combine the course work was
received from the instructors, as confirmed by the author.

## 4. Method

### Controller and tuning workflow

The historical candidate controller has a proportional gain and a
requested-current cap. Its reported frozen settings are 300 A per unit SOC
and 3 A. In the newer experiments, the providers proposed both parameters for
a fixed proportional law and restricted structured control laws.

The documented workflow bounds candidate requests, sends a simulation
candidate to MATLAB/Simulink, and returns numeric measurements for the next
proposal. The MATLAB evaluator records SOC, final SOC spread, mean SOC drop,
the first crossing of a 1% SOC-spread threshold, a sustained crossing time,
and elapsed simulation time. SOC is logged at full
resolution; several other signals are decimated by 100. A first threshold
crossing is not necessarily sustained convergence.

The implementation makes live requests to Google Gemini and OpenRouter and
validates their responses before evaluating a proposal. In parameter mode,
both providers select the gain and cap of the same proportional law. In
structured-design mode, a restricted expression specifies a stateless rule;
local code renders it into MATLAB for an isolated model copy. The expression
language cannot represent iterative NNLS. The OpenRouter minimum-reference
design was explicitly prompted to use minimum rather than mean SOC, so its
different structure is a guided result, not evidence that the models
independently discovered different algorithms. Live requests and simulations
require API credentials and a licensed MATLAB/Simulink installation.

### Application development with LLM APIs

This application integrates existing LLMs into an engineering workflow:
Google Gemini (`gemini-3.5-flash-lite`) and NVIDIA Nemotron through
OpenRouter. The Python client reads the selected provider's API key from an
environment variable and sends an HTTPS POST containing the controller
task, the permitted output format, and, for parameter-loop rounds,
previous aggregate results when available. Gemini's `generateContent`
endpoint receives the key in an `x-goog-api-key` header and requests a JSON
response schema. OpenRouter's Responses API receives a bearer token, model
identifier, instructions, and input. Credentials are not included in the
report or submitted as part of the controller proposal.

The application parses the response and validates the parameter bounds or
the permitted expression tokens before using it. In structured-design mode
it renders the validated expression into a MATLAB function locally, inserts
it into a copy of the model, and evaluates the resulting four requested
currents in Simulink. The parameter loop can send aggregate results to a
subsequent API request, but the reported live 0.5-second parameter runs
each used one initial proposal with no previous feedback. Saved proposals can
also be replayed without another API request. This is an application built
around existing models, not training a new LLM.

The two 0.5-second parameter evaluations each followed one live proposal,
not an iterative optimization campaign; no simulation feedback was supplied
to that first proposal. The 0.5-second Gemini structured-rule evaluation
replayed an earlier live proposal without another API call. These new records
do not restore the historical held-out comparison.

### Simulation comparison

The evaluation uses a four-cell Simulink model. The historical project
summary also reports a frozen candidate and NNLS on two held-out scenarios,
but their raw records are absent. The matched live-experiment comparison
uses the original threshold rule, NNLS, and four AI-proposed candidates on
the same initial SOC vector and simulation settings. The original rule
requests maximum current when a cell exceeds the mean SOC by 1%. The
baselines use the original model; structured candidates use model copies
with their proposed controller installed. All use the same source model
and evaluator hashes. Runs use `ode23t`, relative tolerance `1e-4`,
absolute tolerance `1e-5`, and maximum step `1e-4` seconds.

## 5. Results

### Matched 0.5-second comparison

The following results use one initial condition. SOC spread and mean SOC
drop are in percentage points (100 times the fractional values saved by
the evaluator).
The parameter runs share the fixed proportional structure; the structured
rules are separate proposals. The sustained-crossing metric means the SOC
spread remained at or below 1% through the simulated end time.

| Controller | 0.5 s evaluation | Final spread (pp) | Mean SOC drop (pp) | Sustained 1% time (s) |
|---|---|---:|---:|---:|
| Original rule | ECE 5640 threshold | 3.4146 | 0.2843 | Not reached |
| NNLS | ECE 5640 baseline | 0.0113 | 0.5554 | 0.04055 |
| Gemini | Fixed law, gain 50, cap 2.5 A | 0.0613 | 0.5364 | 0.03857 |
| OpenRouter | Fixed law, gain 100, cap 1.5 A | 0.0236 | 0.5361 | 0.03928 |
| Gemini | Generated mean-reference rule, gain 5, cap 2.5 A | 0.7839 | 0.4722 | 0.09443 |
| OpenRouter | Generated minimum-reference rule, gain 10, cap 5 A | 0.1000 | 0.5375 | 0.03971 |

The OpenRouter minimum-reference run was guided to use a different reference
from the Gemini rule. In this scenario NNLS had the smallest final spread;
the original rule did not reach 1% within 0.5 seconds, and all four
AI-proposed candidates did. The smallest spread does not by itself establish
overall superiority: the controllers also differ in SOC drop. Further
solver-tolerance checks are needed to establish numerical reliability.

### Historical two-case summary

| Held-out case | Candidate first 1% crossing (s) | Candidate final spread (reported value) | NNLS final spread (reported value) | Candidate mean SOC drop (reported value) | NNLS mean SOC drop (reported value) |
|---|---:|---:|---:|---:|---:|
| 1 | 0.040054 | 0.00608 | 0.01152 | 1.23651 | 0.54009 |
| 2 | 0.039713 | 0.00427 | 0.00856 | 0.87316 | 0.62380 |

![Reported summary values for the two held-out cases](figures/results_comparison.png)

The project summary describes the mean-SOC-drop figures in percentage
points. The final-spread numbers are reproduced as reported. **Unit caveat:**
the evaluator stores both `final_spread` and `mean_soc_drop` as differences
between fractional SOC values, while the README presents converted-looking
values with inconsistent scaling. The raw experiment records are not present
in this workspace, so the absolute unit scaling cannot be independently
verified. The comparison above preserves the summary's numbers without
silently converting them. The relative final-spread reductions (about 47% and
50%) are unchanged by a common scale factor.

The candidate's reported final-spread value is lower in both cases, but its
reported mean-SOC-drop value is higher in both. Mean SOC drop is not a
measurement of energy loss. These observations do not establish that
the candidate is better overall.

## 6. Discussion

The pilot illustrates why a single score is inadequate: reducing the final
spread is not the only consideration, and the SOC-drop results
complicate any claim of improvement. One matched scenario and the two
historical held-out scenarios are too few to support a generalization claim.
Numerical reliability requires further solver-tolerance checks.
No energy-loss, cell-heating, peak-current,
or hardware-safety conclusion can be drawn from the reported measurements.
The historical raw run records are absent, so those exact numerical results
are not reproducible from this snapshot alone. The newer live-run JSON
records do not include the full MATLAB time series. A Python demo wrapper is
present, but it retrieves
nearby cached results or uses a heuristic estimate rather than solving a
validated battery-physics model; the current evaluation evidence comes from
Simulink.

The candidate should be interpreted as a simulation observation. The
requested-current cap is a controller parameter; it does not, by itself,
guarantee measured current bounds or physical safety. Likewise, reaching a
1% SOC-spread threshold once does not prove sustained balancing unless the
sustained-crossing metric is examined.

## 7. Conclusion and Future Work

This project presents LLM-assisted parameter tuning and restricted
structured-rule proposals for simulated battery balancing. The matched
single-scenario results demonstrate API-to-Simulink integration and compare
the candidates with original-rule and NNLS baselines, not broad superiority.
In two historical reported held-out runs, the candidate had lower final-spread
summary values but higher mean-SOC-drop summary values. The evidence supports a trade-off observation, not a
claim of broad superiority, energy savings, or safe hardware operation.

Next steps are to restore and archive the raw experiment records; verify
metric units and the exact scenario definitions; rerun more held-out cases;
report sustained threshold crossings; measure energy, heat, and current
limits; and compare against random and Bayesian parameter search under the
same evaluation budget. Any hardware-facing use would require separate
engineering validation and safety review.

## 8. AI Tools, Acknowledgements, and Project Relationship

The project used live Google Gemini (`gemini-3.5-flash-lite`) and OpenRouter
(`nvidia/nemotron-3-ultra-550b-a55b:free`) requests for the new experiments,
as recorded in `report/live_runs`. Copilot assistance was also used in
developing the fixed controller candidate and workflow. The specific
model/provider that generated the historical held-out candidate cannot be
confirmed because its original proposal and evaluation records are absent.

The author reports receiving instructor permission to combine this project
with earlier course work. The Simulink model and earlier rule-based and NNLS
controllers originated in ECE 5640, created by Gaurav Agalave, Martin
Shoraji, and Zhuocheng Han under Dr. Jun Chen (Oakland University, 2026).
They are credited as prior work and comparison infrastructure, not claimed
as new contributions of this course project. New work described here is the
LLM-assisted parameter-tuning workflow and the pilot evaluation.

## References

1. C. Yang, X. Wang, Y. Lu, H. Liu, Q. V. Le, D. Zhou, and X. Chen, “Large
   language models as optimizers,” *International Conference on Learning
   Representations (ICLR)*, 2024. arXiv:2309.03409.
   https://arxiv.org/abs/2309.03409
2. C. Bosio and M. W. Mueller, “Synthesizing interpretable control policies
   through large language model guided search,” *American Control Conference
   (ACC)*, 2025, pp. 583–590. arXiv:2410.05406.
   https://arxiv.org/abs/2410.05406
3. A. Turksoy and A. Teke, “A fast and energy-efficient nonnegative least
   square-based optimal active battery balancing control strategy for
   electric vehicle applications,” *Energy*, vol. 262, Part A, Art. no.
   125409, 2023. https://doi.org/10.1016/j.energy.2022.125409
4. J. Chen, Y. Wang, D. Guo, et al., “Advancing battery research through
   large language models: A review,” *The Innovation*, vol. 7, no. 2, Art.
   no. 101091, 2026 (published online Sep. 2025).
   https://doi.org/10.1016/j.xinn.2025.101091
5. G. Agalave, M. Shoraji, and Z. Han, “ECE 5640 Battery Management System
   Final Project,” Oakland University, 2026. Prior project report and code:
   https://github.com/gsagalave/ECE5640_Cell_Balancing_Project

## Appendix: Reproducibility

The project README describes setup and commands for both providers.
The `report/live_runs` directory contains the archived proposal, metrics,
model identifiers, and hashes for the new experiments; baseline records are
in `matched_baselines_05s`. Full MATLAB output
files were retained in the local session workspace, not in this repository.
The historical held-out comparison remains missing its raw records.
