# Presentation and demo recording guide

Use the [main PowerPoint](../presentation/LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers.pptx)
and [slide-by-slide speaker script](speaker_script.md). The deck contains
two demo slides. Slide 10 embeds the
[silent demo](LLM-Assisted%20Battery%20Cell%20Balancing%20Controllers%20-%20Silent%20Demo.mp4):
52 seconds, accelerated to twice the speed of the earlier demo video.

## Record with your own voice

1. Open the main PowerPoint in the desktop app and start Slide Show mode.
2. On slide 10, click the video or its play control. Speak over the silent
   clip using the timed cues in the speaker script. The video has no audio
   track, so there is no AI voiceover to mute.
3. Use PowerPoint's **Record** feature and select your microphone to record
   the slides and your narration. Practice starting the video once before
   recording, then review the resulting audio and video playback.
4. Export the recorded presentation as an MP4 and upload it to an
   instructor-accessible location. Add the upload link to `README.md`.

The demo replays sampled saved Simulink trajectories and metrics; it does not
make a new API request or run a new simulation. Original computation time
is omitted. A requested-current cap is not a measured-current guarantee, and
mean SOC drop is not an energy-loss measurement.

The earlier AI-narrated videos and their [script](presentation_script.md)
remain available separately; their slide visuals are recreated and do not
match the updated 12-slide PowerPoint. Regenerating the PowerPoint from the
report generator overwrites manual edits and the embedded demo slides.
