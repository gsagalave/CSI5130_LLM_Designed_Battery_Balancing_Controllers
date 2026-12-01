# Speaker script: LLM-Assisted Battery Cell Balancing Controllers

Use the main presentation and speak at a comfortable pace. Slide 10 contains
an embedded, silent 52-second demo. Start the video by clicking it in Slide
Show mode and use the timed cues below to narrate as it plays. Allow about
five to six minutes overall, depending on speaking pace.

## Slide 1 - Introduction

Hello, I am Gaurav Agalave. This project investigates how large language
models can help propose battery cell-balancing controllers for evaluation in
Simulink. The main contribution is an application that connects LLM APIs to
a controller-design and simulation workflow. This is a simulation-only
study, not a hardware safety demonstration.

## Slide 2 - Cell balancing: what and why?

Cells in a series battery pack can have different states of charge, or SOC.
The weakest or fullest cell can limit the usable capacity of the pack.
Our model uses flyback converters for active cell-to-pack balancing,
transferring energy from higher-SOC cells to the pack. The objective is to
reduce the spread between the highest and lowest cell SOC.

## Slide 3 - Prior ECE 5640 system and limits

The four-cell plant and earlier controllers come from the ECE 5640 project.
Four SOC measurements enter a high-level controller, which produces four
requested currents for the PWM and flyback converters. The original
threshold rule and nonnegative least-squares controller, or NNLS, serve as
baselines. The earlier work reported a numerically divergent rule-based run,
and its simplified components limit conclusions about real batteries.

## Slide 4 - Application development with LLM APIs

This project addresses the course requirement for application development
with LLM APIs. We use existing models rather than training a new LLM. The
application contribution is the workflow that connects model-generated
controller proposals to a battery circuit and measurable simulation results.

Python sends a controller-design prompt and JSON output requirements over
HTTPS to Google Gemini or NVIDIA Nemotron through OpenRouter. The provider
returns parameters or a restricted control expression. The application
validates the response, then locally renders structured rules into MATLAB
for an isolated model copy. Simulink evaluates the controller and records
SOC spread and threshold times. API keys stay in environment variables.

The parameter loop can use numerical feedback in a later request, but the
reported first proposals had no previous feedback. Saved proposals and
metrics make the experiments reviewable.

## Slide 5 - Two different proposed rule structures

Both providers generated structured rules. Gemini's rule requests current
in proportion to a cell's SOC above the mean, with gain 5 and a 2.5-amp
requested-current cap. OpenRouter's rule uses SOC above the minimum, with
gain 10 and a 5-amp cap. OpenRouter was explicitly asked to use the minimum
reference, so this is a guided difference, not independent discovery.

## Slide 6 - Generated-rule tests

Both rules first completed a 0.002-second integration test. In the
0.5-second runs, Gemini's mean-reference rule finished at approximately
0.784 percentage points of SOC spread, and OpenRouter's guided rule at
0.100 percentage points. Both sustained a spread at or below 1% through
the end of the run. The current expression language cannot generate an
iterative NNLS solver.

## Slide 7 - Parameter runs

In separate runs, both providers tuned the same fixed proportional law.
Gemini selected gain 50 and cap 2.5 amps; OpenRouter selected gain 100 and
cap 1.5 amps. Their final spreads were 0.0613 and 0.0236 percentage points,
respectively. Both sustained the 1% threshold from about 0.04 seconds
through the simulation end. These were single proposals, not a multi-round
optimization campaign.

## Slide 8 - Matched comparison

For the matched comparison, all controllers used the same initial SOC
values, duration, and evaluator settings. The original threshold rule ended
at 3.4146 percentage points and did not reach 1% within 0.5 seconds. NNLS
ended at 0.0113 percentage points and sustained the threshold from about
0.041 seconds. All four AI-proposed candidates also sustained it. NNLS had
the smallest final spread in this scenario, but one scenario does not
establish a general winner.

## Slide 9 - Demo: API-to-Simulink workflow

Next, I will show a replay of saved API proposals and Simulink results.
The application validates each proposal before evaluation. The demo shows
the original rule, NNLS, and four AI candidates using the same scenario.
The computation time has been skipped; this is not a new live API call or
simulation.

## Slide 10 - Demo: recorded simulation results

**Click the video once to start it, then narrate over the silent clip.**

**0:00–0:15 — Workflow:** The application connects Gemini and OpenRouter
proposals to the Simulink circuit. These are archived results for the
same four initial SOC values and a 0.5-second simulation.

**0:15–0:27 — Baselines:** These are the recorded cell SOC trajectories.
The horizontal axis is simulated time. The original rule did not reach
the 1% threshold, while NNLS did.

**0:27–0:41 — AI proposals:** These four plots show the parameter and
structured-rule candidates. All four sustained the threshold through the
end of this scenario. The OpenRouter minimum-reference rule was guided.

**0:41–0:52 — Results:** This table also shows mean SOC drop. NNLS had the
smallest final spread here, but mean SOC drop is not an energy-loss
measurement. More scenarios and numerical checks are needed.

## Slide 11 - Demo and next steps

The next steps are to test additional matched scenarios, examine numerical
reliability, and measure energy and current. A requested-current cap is not
a measured-current guarantee, and these simulations do not establish
hardware safety.

## Slide 12 - Credits and questions

The prior ECE 5640 model and controllers were created by Gaurav Agalave,
Martin Shoraji, and Zhuocheng Han under Dr. Jun Chen. The earlier work is
used with instructor permission. Full references and limitations are in
the report. Thank you.
