# Presentation narration: LLM-Assisted Battery Cell Balancing Controllers

## Slide 1 - Introduction

Hello, I am Gaurav Agalave. This project explores how large language models
can help propose battery cell-balancing controllers for evaluation in
Simulink. The main contribution is an application that integrates existing
LLM APIs into a battery-controller design and evaluation workflow. The work
is a simulation-only pilot, not a hardware safety demonstration.

## Slide 2 - Cell balancing

Cells connected in series can have different states of charge, or SOC.
The weakest or fullest cell can constrain how much of the pack's capacity
is usable. In this active cell-balancing model, flyback converters transfer
energy from higher-SOC cells to the pack. Our goal is to reduce the
difference between the highest and lowest cell SOC.

## Slide 3 - Prior system

The four-cell plant and its earlier controllers come from the ECE 5640
project. Four SOC measurements enter a high-level controller, which produces
four requested currents for the downstream pulse-width modulation and
flyback converters. The earlier threshold rule and nonnegative
least-squares, or NNLS, controller are our baselines. The earlier work
reported numerical divergence in one threshold-rule run, and its simplified
simulation components limit conclusions about real batteries.

## Slide 4 - Application development with LLM APIs

This slide explains how the project addresses the course requirement:
application development with LLM APIs. The application integrates existing
large language models into a specific engineering task, rather than training
a new model. Its contribution is the workflow connecting model-generated
controller proposals to a four-cell Simulink circuit and measurable results.

First, Python sends a controller-design prompt and JSON output requirements
over HTTPS to Google Gemini or NVIDIA Nemotron through OpenRouter. The prompt
describes the allowed controller inputs, requested-current limits, and output
format. The provider returns a proposal containing parameters or a restricted
control expression. The application checks that response against its
constraints. For a structured rule, it renders MATLAB locally and installs
the rule in a copy of the model. Simulink then evaluates the controller and
returns measurements such as SOC spread and threshold time.

The parameter loop can use numerical feedback in a later API request, though
our reported first proposals had no previous feedback. API keys stay in
environment variables, and saved proposals and metrics make the experiments
reviewable. These live provider integrations and the domain-specific
validation and simulation workflow are the application-development work.

## Slide 5 - Generated rules

Both providers generated structured rule proposals. Gemini's rule requests
current in proportion to a cell's SOC above the mean, with gain five and a
two-point-five-amp requested-current cap. OpenRouter's rule uses a cell's
SOC above the minimum, with gain ten and a five-amp cap. OpenRouter was
specifically asked to use the minimum reference. The two designs therefore
show different structures, but are not evidence of independent discovery.
The current caps limit the requested current; they do not prove measured
current or hardware safety.

## Slide 6 - Generated-rule runs

Both generated rules first completed a two-millisecond integration smoke
test. In half-second replays, Gemini's mean-reference rule finished with a
SOC spread of approximately zero point seven eight four percentage points,
and OpenRouter's guided minimum-reference rule finished at approximately
zero point one zero zero percentage points. Both sustained a spread at or
below one percent through the end of the simulation. The expression language
supports stateless rules, not an iterative NNLS algorithm.

## Slide 7 - Parameter proposals

In a separate experiment, each provider proposed gain and current-cap
parameters for the same fixed proportional law. Gemini selected gain fifty
and cap two point five amps; OpenRouter selected gain one hundred and cap
one point five amps. Their final SOC spreads were zero point zero six one
three and zero point zero two three six percentage points, respectively.
Both remained at or below one percent by approximately forty milliseconds
through the simulation end. Each result came from a single initial
proposal, not a multi-round optimization campaign.

## Slide 8 - Matched comparison

The matched comparison uses the same initial cell SOC values, solver
settings, and half-second duration. The original threshold rule ended at
three point four one four six percentage points and did not reach one
percent. NNLS ended at zero point zero one one three percentage points and
sustained the threshold from approximately forty-one milliseconds. All four
AI-proposed candidates also sustained it within this scenario. NNLS had
the smallest final spread here, but mean SOC drop also differs between
controllers. This single scenario does not establish a general winner.
Further solver-tolerance checks are needed.

## Slide 9 - Demo and next steps

The accompanying demo replays archived API proposals and actual recorded
Simulink trajectories. It does not claim that a new API call or simulation
is occurring during the video. The visualization skips the minutes of
computation from the original runs. Next, we would test more matched
scenarios, examine numerical reliability, and measure energy and current.
The simulation does not establish hardware safety.

## Slide 10 - Credits

The prior ECE 5640 model and controllers were created by Gaurav Agalave,
Martin Shoraji, and Zhuocheng Han under Dr. Jun Chen. The earlier work is
used with instructor permission. The report provides the full citations and
limitations. Thank you.

# Demo narration

## Demo 1 - Workflow and provenance

This is a replay of saved project evidence, not a live API request or a new
simulation. The application-development requirement is addressed by
integrating Google Gemini and OpenRouter APIs into an application for
four-cell battery balancing. It requests bounded controller proposals,
validates each response, and evaluates it in the Simulink circuit.
The recordings were generated using the same
initial SOC values and half-second simulated duration.

## Demo 2 - Original rule and NNLS

Here are the recorded SOC trajectories for the original threshold rule and
NNLS. The horizontal axis is simulated time, not wall-clock computation
time. The original rule did not reach a one-percent spread within this
interval. NNLS reached and sustained the threshold and ended with a final
spread of about zero point zero one one three percentage points.

## Demo 3 - AI proposals

The Gemini parameter proposal and the OpenRouter parameter proposal both
use the same fixed proportional controller with different settings. The
structured Gemini rule uses the pack mean; the guided OpenRouter rule uses
the minimum SOC. These saved results all reached and sustained the
one-percent threshold through half a second. These are simulation outcomes,
not evidence of safe real-world operation or general performance.

## Demo 4 - Comparison and limitations

The table compares the original rule, NNLS, and four AI-proposed candidates
using final SOC spread, mean SOC drop, and sustained threshold time. In
this one scenario, NNLS has the smallest final spread. Mean SOC drop is not
an energy-loss measurement. Further scenarios and solver checks are needed
before drawing broader conclusions.
