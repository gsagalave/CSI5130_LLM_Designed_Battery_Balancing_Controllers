# LLM-Assisted Battery Cell Balancing Controllers

CSI-4130/5130 Artificial Intelligence - Course Project (Fall 2026)

Author: Gaurav Agalave

This project integrates existing LLM APIs with a four-cell Simulink battery
balancing model. Python requests bounded controller parameters or restricted
structured control laws, validates the proposals, and evaluates them against
the original threshold-rule and NNLS controllers.

**Status:** Simulation pilot, report, presentation, and recorded demo completed.
The results demonstrate API-to-Simulink integration in one matched scenario,
not general controller superiority or hardware safety.

## Presentation and Report

- [Watch the recorded presentation and demo on YouTube](https://youtu.be/r28ISETP2zA)
- [Project report (PDF)](report/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers.pdf)
- [Editable report](report/final_report.md)
- [Presentation slides](presentation/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers.pptx)
- [Presentation video (MP4)](presentation/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers.mp4)
- [Silent demo replay](demo/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers%20-%20Silent%20Demo.mp4)
- [Slide-by-slide speaker script](demo/speaker_script.md)
- [Recording guide](demo/recording_guide.md)

The silent demo replays saved simulation results; it does not perform a live
API request or a new simulation.

## Problem and Course Requirement

Battery cells can start at different states of charge (SOC). In a series pack,
the weakest cell limits usable capacity, so balancing aims to reduce the
SOC spread. Controller design involves trade-offs between balancing speed,
charge redistribution, and electrical constraints.

This project addresses **Application Development with LLM APIs** by building
an engineering application around existing models from Google Gemini and
OpenRouter. It does not train or fine-tune an LLM.

The implemented workflow is:

1. Python reads the selected provider's API key from the process environment.
2. It sends an HTTPS request containing the controller task and permitted
   response format. Parameter-loop requests can include previous aggregate
   simulation results when available.
3. The application parses the response and validates numeric bounds or
   permitted expression tokens.
4. Parameter mode evaluates a fixed proportional controller with the proposed
   settings. Structured-design mode renders a MATLAB Function locally and
   installs it in an isolated copy of the Simulink model.
5. Simulink evaluates the controller; the application records proposals,
   metrics, provider metadata, and model/evaluator hashes.

Gemini uses the Developer API `generateContent` endpoint with an
`x-goog-api-key` header. OpenRouter uses its Responses API with bearer
authentication. The application sends controller descriptions and aggregate
numeric feedback, not Simulink model files or source code.

The reported 0.5-second parameter runs each used one live proposal, not an
iterative optimization campaign. The Gemini structured-rule evaluation
replayed an earlier live proposal without another API request. The OpenRouter
structured proposal was explicitly guided to use a minimum-SOC reference.

## Matched Simulation Results

All six evaluations used initial SOC `[0.90, 0.78, 0.86, 0.81]`, a 0.5-second
stop time, and matching source model/evaluator hashes and solver settings:
`ode23t`, `RelTol=1e-4`, `AbsTol=1e-5`, and `MaxStep=1e-4`.

SOC spread and mean SOC drop below are in percentage points (pp).
"Sustained 1% time" is the time from which spread stayed at or below 1 pp
through the end of the 0.5-second simulation.

| Controller | Proposal/settings | Final spread (pp) | Mean SOC drop (pp) | Sustained 1% time (s) |
|---|---|---:|---:|---:|
| Original rule | ECE 5640 threshold rule | 3.4146 | 0.2843 | Not reached |
| NNLS | ECE 5640 baseline | 0.0113 | 0.5554 | 0.04055 |
| Gemini parameters | Fixed law; gain 50, cap 2.5 A | 0.0613 | 0.5364 | 0.03857 |
| OpenRouter parameters | Fixed law; gain 100, cap 1.5 A | 0.0236 | 0.5361 | 0.03928 |
| Gemini structured rule | Mean reference; gain 5, cap 2.5 A | 0.7839 | 0.4722 | 0.09443 |
| OpenRouter structured rule | Guided minimum reference; gain 10, cap 5 A | 0.1000 | 0.5375 | 0.03971 |

NNLS had the smallest final spread in this scenario. All four AI-proposed
candidates sustained the 1% threshold within the simulated interval; the
original threshold rule did not. These results do not establish which
controller is best overall.

Proposal, metric, and hash records are archived in
[`report/live_runs`](report/live_runs), including the
[matched baselines](report/live_runs/matched_baselines_05s). Full MATLAB
time-series outputs are not included in this repository.

An older two-case summary is discussed separately in the report. Its raw
records are missing and its displayed metric scaling remains unresolved;
it is not part of the matched comparison above.

## Scope and Limitations

- Evaluation covers one four-cell initial condition, not a held-out
  generalization study.
- Further solver-tolerance checks are needed to establish numerical reliability.
- Mean SOC drop is not an energy-loss measurement. Energy, heat, peak-current,
  and hardware-safety conclusions are not established.
- A requested-current cap does not guarantee measured-current limits.
- Structured proposals support stateless expressions using SOC values,
  arithmetic, comparisons, and bounded operations. They cannot express an
  iterative NNLS solver, stateful controller, or arbitrary MATLAB code.
- The [Python simulator wrapper](twin/simulator.py) uses cached results or a
  heuristic estimate; it is not a validated physics-based digital twin.
- Random-search and Optuna modules are present, but equal-budget comparison
  experiments, a completed BMS Copilot, and a validated Python twin remain
  future work.

## Running the Project

### Prerequisites

- Windows and Python 3.10-3.12 for MATLAB R2024b Engine compatibility.
- MATLAB R2024b with Simulink and Simscape Electrical for simulations.
- A provider API key for live requests; check current model availability,
  pricing, and data terms before running.

From the repository root, install the declared Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

### Open the Simulink Model

In MATLAB, set the current folder to the repository root, then run:

```matlab
addpath(fullfile(pwd, 'simulink'));
open_system('Battery_Balancing_CSI5130');
```

### Offline Results Replay

```powershell
python demo\show_results.py
```

This replays historical summary values, not the complete matched comparison,
and does not run MATLAB or make API requests. Use the table above and archived
JSON records for the matched results.

### Live Parameter Proposals

Enter an OpenRouter key without putting it in source control:

```powershell
$env:OPENROUTER_API_KEY = (Get-Credential -UserName 'OpenRouter' -Message 'Enter your API key as the password').GetNetworkCredential().Password
```

Request one proposal without running MATLAB:

```powershell
python -m optimizer.openrouter --output eval\proposal_001.json
```

Request and evaluate one proposal:

```powershell
python -m optimizer.loop --provider openrouter --rounds 1 --stop-time 0.002 --output-dir eval\openrouter_smoke
```

For Gemini, set the key and explicitly acknowledge billing and data terms:

```powershell
$env:GEMINI_API_KEY = (Get-Credential -UserName 'Gemini' -Message 'Enter your API key as the password').GetNetworkCredential().Password
python -m optimizer.loop --provider gemini --rounds 1 --stop-time 0.002 --output-dir eval\gemini_smoke --confirm-google-billing --consent-google-data
```

The parameter loop supports 1-10 rounds and stop times up to 0.5 seconds.
Use a new output directory for each run. A 0.002-second run is an integration
smoke test, not a balancing-performance comparison. Longer simulations may
take many minutes per round.

Provider model identifiers are configured in
[`optimizer/openrouter.py`](optimizer/openrouter.py) and
[`optimizer/gemini.py`](optimizer/gemini.py). Verify their validity and
availability with the provider before running. Do not send sensitive results;
Google's free-tier data terms may allow submitted content to improve products.
Keys are not written to run records. Remove each key when finished:

```powershell
Remove-Item Env:\OPENROUTER_API_KEY
Remove-Item Env:\GEMINI_API_KEY
```

### Structured Control-Law Proposals

With the corresponding provider key set:

```powershell
python -m optimizer.design_loop --provider openrouter --stop-time 0.002 --output-dir eval\openrouter_design
python -m optimizer.design_loop --provider gemini --stop-time 0.002 --output-dir eval\gemini_design --confirm-google-billing --consent-google-data
```

Each command needs a new output directory and saves the proposal, rendered
controller, model copy, simulation output, and metrics. The original model is
not modified. Optional `--reference minimum` or `--reference mean` constrains
the proposal's reference.

Replay a saved structured proposal without another API call:

```powershell
python -m optimizer.design_loop --design-file eval\gemini_design\round_001.json --stop-time 0.5 --output-dir eval\gemini_design_repeat
```

### Repeating the Classical Baselines

Run from the repository root in PowerShell. Output MAT files must not already
exist:

```powershell
matlab -batch "addpath('simulink'); disp(csi_evaluate_candidate(50,2.5,0.5,fullfile(pwd,'rule.mat'),'rule',[0.90 0.78 0.86 0.81]))"
matlab -batch "addpath('simulink'); disp(csi_evaluate_candidate(50,2.5,0.5,fullfile(pwd,'nnls.mat'),'nnls',[0.90 0.78 0.86 0.81]))"
```

Record source model and evaluator hashes when repeating comparisons. The gain
and cap arguments above belong to the inactive candidate branch; they do not
tune the baseline controllers.

### Offline Tests

```powershell
python -m unittest discover -s tests -p 'test_*.py'
```

The tests mock API requests and do not require provider keys or live simulations.

## Regenerating Deliverables

To regenerate the ECE-style report:

```powershell
python report\generate_deliverables.py --ece-report
```

To regenerate the Oakland-themed presentation from its template:

```powershell
python report\generate_deliverables.py --oakland-presentation
```

**Back up the current deliverables first.** Regeneration overwrites the
corresponding output. Rebuilding the presentation removes manual slide edits,
the added demo slides and embedded video, and recorded narration. It does not
recreate the final recorded presentation.

## Repository Layout

| Location | Contents |
|---|---|
| [`simulink/`](simulink) | Four-cell model, evaluator, and generated-controller preparation |
| [`optimizer/`](optimizer) | API clients, proposal validation, evaluation loops, and search modules |
| [`tests/`](tests) | Offline API and structured-controller tests |
| [`report/`](report) | Report, generator, figures, and archived experiment JSON |
| [`presentation/`](presentation) | Final slides, recorded presentation, and source theme |
| [`demo/`](demo) | Results replay, videos, speaker scripts, and recording instructions |
| [`twin/`](twin) | Cache/heuristic Python wrapper; not a validated physics twin |
| [`agent/`](agent) | Experimental assistant modules; not a completed BMS Copilot |

## Earlier Work and Acknowledgements

The Simulink battery model and original rule-based and NNLS controllers were
built for ECE 5640 at Oakland University in 2026 by Gaurav Agalave, Martin
Shoraji, and Zhuocheng Han, under Dr. Jun Chen. Instructor permission to
combine the course work has been received.

New CSI-4130/5130 work comprises LLM API integration, bounded parameter and
restricted structured-rule proposals, their Simulink evaluation workflow,
the matched pilot comparison, and project deliverables. The earlier model
and classical controllers are credited as prior work.

See the [report references](report/final_report.md#references) for research
sources and the NNLS method used by the earlier project.

AI use: An AI assistant supported brainstorming, implementation, and drafting.
