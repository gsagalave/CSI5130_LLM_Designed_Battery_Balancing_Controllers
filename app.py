"""Local interface for viewing results and running the bounded tuning loop."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import streamlit as st

from optimizer.openrouter import validate_candidate
from agent.copilot_fast import copilot_answer, demo_code_generation

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "eval"


def result_files() -> list[Path]:
    files = list(RESULTS.glob("*/*.json")) + list(RESULTS.glob("gui_runs/*/*.json"))
    return sorted(
        path for path in files
        if path.name in {"rule.json", "nnls.json", "candidate.json"}
        or (path.name.startswith("round_") and path.name.endswith(".json"))
    )


st.set_page_config(page_title="BMS Copilot - Battery Balancing", layout="wide")
st.title("🔋 BMS Copilot - Battery Balancing Controller Design")
st.caption("AI-powered battery cell balancing research.")

st.header("View saved results")
files = result_files()
if files:
    selected = st.selectbox("Result", files, format_func=lambda path: str(path.relative_to(ROOT)))
    try:
        record = json.loads(selected.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError("Result is not a JSON object.")
        st.write(f"Status: {record.get('status', 'not recorded')}")
        if record.get("candidate") is not None:
            st.subheader("Parameters")
            st.json(record["candidate"])
        if record.get("metrics") is not None:
            st.subheader("Simulation metrics")
            st.caption(
                "SOC spread and mean SOC drop are fractions; multiply by 100 for percentage points. "
                "Balance time is the first 1% crossing in simulation seconds; null means not reached. "
                "SOC drop is not measured energy loss."
            )
            st.json(record["metrics"])
        if record.get("error"):
            st.error(str(record["error"]))
        with st.expander("Full saved record"):
            st.json(record)
        if record.get("status") == "completed" and record.get("candidate") is not None:
            candidate = validate_candidate(record["candidate"])
            st.subheader("Run this saved proposal")
            st.caption(
                "Uses the current model and original SOC scenario. No API request or API key is needed. "
                "A longer simulation can take many minutes."
            )
            with st.form("saved_proposal"):
                replay_time = st.number_input(
                    "Saved proposal stop time (simulation seconds)", min_value=0.001, max_value=0.5,
                    value=0.5, step=0.001, format="%.3f",
                )
                replay = st.form_submit_button("Run saved proposal")
            if replay:
                output = RESULTS / "gui_runs" / uuid.uuid4().hex
                command = [
                    sys.executable, "-m", "optimizer.compare_baselines",
                    "--controllers", "candidate", "--gain", str(candidate["gain_amps_per_soc"]),
                    "--cap", str(candidate["max_current_amps"]), "--stop-time", str(replay_time),
                    "--output-dir", str(output), "--proposal-record", str(selected),
                ]
                with st.spinner("Running the saved proposal in MATLAB. This may take several minutes."):
                    try:
                        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
                    except OSError as error:
                        st.error(f"Could not start the simulation: {error}")
                    else:
                        if result.returncode == 0:
                            st.success(f"Simulation completed. Results: {output.relative_to(ROOT)}")
                        else:
                            st.error(f"Simulation failed. Results or error records: {output.relative_to(ROOT)}")
                        if result.stdout:
                            st.text(result.stdout)
                        if result.stderr:
                            st.text(result.stderr)
                        st.info("Refresh the page and select the new candidate.json result above.")
    except (OSError, ValueError) as error:
        st.error(f"Cannot read result: {error}")
else:
    st.info("No saved simulation results were found.")

st.header("Run an LLM feedback experiment")
st.write(
    "Each round requests bounded parameters and runs the existing Simulink model. "
    "Later rounds send aggregate numerical feedback. The original SOC scenario is used."
)
st.warning(
    "Only proceed if you have permission to share the fixed controller description and aggregate "
    "results with the selected provider. Google may use free-tier content to improve its products. "
    "The app cannot verify billing: a paid-tier project can incur charges."
)
with st.form("experiment"):
    provider = st.selectbox("Provider", ["Gemini", "OpenRouter"])
    rounds = st.number_input("Rounds", min_value=1, max_value=10, value=1, step=1)
    stop_time = st.number_input(
        "Stop time (simulation seconds)", min_value=0.001, max_value=0.5,
        value=0.002, step=0.001, format="%.3f",
    )
    consent = st.checkbox("I consent to sharing the controller description and numerical feedback with the selected provider.")
    free_tier = st.checkbox("I verified the selected API project and model are free for these requests.")
    submitted = st.form_submit_button("Run experiment")

if submitted:
    key_name = "GEMINI_API_KEY" if provider == "Gemini" else "OPENROUTER_API_KEY"
    if not consent or not free_tier:
        st.error("Confirm both data sharing and free-tier eligibility before starting.")
    elif not os.environ.get(key_name):
        st.error(f"{key_name} is not set. Follow the README instructions, then restart the app.")
    else:
        output = RESULTS / "gui_runs" / uuid.uuid4().hex
        command = [
            sys.executable, "-m", "optimizer.loop", "--provider", provider.lower(),
            "--rounds", str(rounds), "--stop-time", str(stop_time), "--output-dir", str(output),
        ]
        if provider == "Gemini":
            command.extend(["--confirm-free-tier", "--consent-google-data"])
        with st.spinner("Running the experiment. MATLAB simulations may take several minutes per round."):
            try:
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
            except OSError as error:
                st.error(f"Could not start the experiment: {error}")
            else:
                if result.returncode == 0:
                    st.success(f"Experiment completed. Results: {output.relative_to(ROOT)}")
                else:
                    st.error(f"Experiment failed. Results or error records: {output.relative_to(ROOT)}")
                if result.stdout:
                    st.text(result.stdout)
                if result.stderr:
                    st.text(result.stderr)
                st.info("Refresh the page to select newly saved results above.")

# ============================================================================
# NEW: BMS COPILOT CHAT & CODE GENERATION DEMO
# ============================================================================

st.divider()
st.header("🤖 BMS Copilot: Ask Questions About Battery Balancing")

col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("💬 Chat with AI Expert")
    st.write("Ask questions about battery balancing. The AI uses real experimental data to answer.")
    
    # Initialize chat history
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = [
            {"role": "assistant", "content": "👋 Hi! I'm the BMS Copilot. Ask me about battery balancing controllers. Example: 'Why did the rule-based controller never finish?'"}
        ]
    
    # Display chat
    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.write(message["content"])
    
    # Chat input
    if user_input := st.chat_input("Ask me anything about battery balancing..."):
        # Add user message
        st.session_state.chat_history.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.write(user_input)
        
        # Get copilot answer
        with st.spinner("Thinking..."):
            answer = copilot_answer(user_input)
        
        # Add assistant response
        st.session_state.chat_history.append({"role": "assistant", "content": answer})
        with st.chat_message("assistant"):
            st.write(answer)

with col2:
    st.subheader("📝 Generated Controller Code")
    st.write("Example code the LLM would generate in code mode:")
    
    with st.expander("View sample controller"):
        code = demo_code_generation()
        st.code(code, language="python")
    
    st.info("""
**Code Generation Mode (Demo)**
- LLM writes complete controller code
- Sandbox safely executes the code
- Simulator tests controller performance
- LLM iterates based on results
""")

# ============================================================================
# CODE MODE: GENERATE → TEST → ITERATE
# ============================================================================

st.divider()
st.header("⚡ Code Mode: AI-Designed Controllers")
st.write("Watch the LLM generate, test, and iterate on controller designs in real-time.")

# Initialize code mode session state
if "code_mode_trials" not in st.session_state:
    st.session_state.code_mode_trials = []

col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("🔄 Code Generation Loop")
    
    num_trials = st.slider("How many trials to run?", min_value=1, max_value=5, value=2, step=1)
    
    if st.button("🚀 Start Code Mode (Generate → Test → Iterate)"):
        from agent.copilot_fast import run_code_mode_iteration
        
        st.session_state.code_mode_trials = []
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        with st.spinner("Running code mode iterations..."):
            for trial_num in range(1, num_trials + 1):
                progress_bar.progress(trial_num / num_trials)
                status_text.text(f"Running Trial {trial_num}/{num_trials}...")
                
                # Get previous results for improvement feedback
                previous_result = st.session_state.code_mode_trials[-1] if st.session_state.code_mode_trials else None
                
                # Run iteration
                result = run_code_mode_iteration(trial_num, previous_result)
                st.session_state.code_mode_trials.append(result)
        
        status_text.text("✅ All trials completed!")
        progress_bar.empty()

# Display trial results
if st.session_state.code_mode_trials:
    st.subheader("📊 Trial Results")
    
    for idx, trial_result in enumerate(st.session_state.code_mode_trials):
        trial_num = trial_result["trial_number"]
        test_results = trial_result["test_results"]
        
        with st.expander(f"Trial {trial_num}: {test_results.get('status', '?').upper()}", 
                        expanded=(idx == len(st.session_state.code_mode_trials) - 1)):
            
            # Metrics
            col_metric1, col_metric2, col_metric3 = st.columns(3)
            
            with col_metric1:
                balance_time = test_results.get("balance_time_s")
                if balance_time:
                    st.metric("Balance Time", f"{balance_time*1000:.1f} ms")
                else:
                    st.metric("Balance Time", "❌ Timeout")
            
            with col_metric2:
                final_spread = test_results.get("final_spread")
                st.metric("Final Spread", f"{final_spread:.4f}" if final_spread else "N/A")
            
            with col_metric3:
                soc_drop = test_results.get("mean_soc_drop")
                st.metric("Mean SOC Drop", f"{soc_drop:.4f}" if soc_drop else "N/A")
            
            # Improvement vs previous
            if trial_result.get("improvement"):
                st.info(f"**Improvement**: {trial_result['improvement']}")
            
            # Show code
            with st.expander("View Generated Code"):
                st.code(trial_result["controller_code"], language="python")
            
            # Show full metrics
            with st.expander("Full Test Metrics"):
                st.json({k:v for k,v in test_results.items() if k != "controller_code"}, expanded=False)

with col2:
    st.subheader("📈 Summary")
    
    if st.session_state.code_mode_trials:
        # Create summary table
        summary_data = []
        for trial in st.session_state.code_mode_trials:
            test = trial["test_results"]
            summary_data.append({
                "Trial": trial["trial_number"],
                "Status": test.get("status", "?"),
                "Balance Time (ms)": f"{test.get('balance_time_s', 0)*1000:.1f}" if test.get("balance_time_s") else "❌",
                "Spread": f"{test.get('final_spread', 0):.4f}",
                "SOC Drop": f"{test.get('mean_soc_drop', 0):.4f}"
            })
        
        st.dataframe(summary_data, use_container_width=True)
        
        # Find best trial
        best = max(
            (t for t in st.session_state.code_mode_trials if t["test_results"]["status"] == "success"),
            key=lambda t: t["test_results"].get("balance_time_s") or float("inf"),
            default=None
        )
        
        if best:
            st.success(f"🏆 Best: Trial {best['trial_number']} ({best['test_results']['balance_time_s']*1000:.1f}ms)")
    else:
        st.info("Run trials to see results")


