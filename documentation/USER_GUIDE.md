# User guide

SPECTRA is a workstation for digital signal processing and spectrum analysis. It generates signals, damages them the way a real channel would, and shows how well detectors, filters and receivers deal with that.

**Where the signals come from.** Every signal is computed on this computer from the settings on the screen. SPECTRA does not read an antenna, a microphone or a file. Every curve and number is the result of a calculation on such a signal. Nothing is drawn for decoration.

## First steps

1. Open **Overview** and press *Open* next to one of the things to try.
2. Change a setting on the right. The result is computed again at once.
3. Zoom into a plot by dragging over the part you want to see.
4. Open **Performance Laboratory**, choose an example and press *Run*.
5. Press *Save* in the box *Experiment*, then open **Experiments** and make a PDF report.

## The window

| Part | What it shows |
|---|---|
| Left | The thirteen workspaces |
| Top | Workspace, state of the calculation, sampling frequency, open experiment, connection to the engine, theme |
| Right | Settings of the workspace |
| Middle | Plots, with the readings below them |

The engine is the part that calculates. It runs as a separate process on this computer. If it stops, the top bar says so and offers to start it again.

## Entering values

- Type a number with its unit: `1.5 MHz`, `200 us`, `-3 dB`. Without a unit the unit shown in the field is used.
- *Enter* accepts, *Escape* goes back to the old value.
- The up and down arrow keys change a value by one step, together with *Shift* by ten steps.
- A value that is not possible is refused with a reason.
- **Random seed**: the same seed always gives the same noise, data and fading. Change it to see another random case.

## Plots

| To do this | Mouse | Keyboard, after clicking the plot |
|---|---|---|
| Zoom to a part | Drag over it | `+` and `-` |
| Zoom around the pointer | Wheel | |
| Move sideways | *Shift* and wheel | Arrow keys |
| Show everything | Double-click | *Home* |

Long signals are thinned out for the screen, but no peak is lost. After zooming in, the plot is drawn again from the complete data. **CSV** saves every computed point. **PNG** saves the picture.

Colours have a fixed meaning: a signal keeps its colour in all plots of a workspace. Dashed grey lines are references.

## The laboratories

### Signal Generator
Builds a signal from up to several components: sine, cosine, square, triangle, sawtooth, chirp, impulse and noise. Shows the waveform and the power spectral density, with power, peak, crest factor and occupied bandwidth.

### Spectrum Analyzer
Works like a bench analyser. A list of signals forms the scene, and the analyser sweeps over it continuously, each time with new noise. Set centre, span and resolution at the borders of the screen. *Hold* keeps a copy of a trace to compare with. The waterfall shows how the spectrum changes over time.

### Modulation Laboratory
One modulation, one set of errors. Phase, frequency and timing errors are *not* corrected here, so you see each one directly in the constellation and in the eye diagram.

### Filter Designer
Designs FIR and IIR filters and shows magnitude, phase, group delay, impulse and step response, and zeros and poles. *Smallest order* finds the smallest filter that meets a pass band and a stop band. A test signal shows what the filter does in practice.

### Channel Simulator
Echoes, fading, oscillator and clock errors, interference and noise, alone or together. The readings compare the received symbols with the sent ones.

### Signal Detection
Finds signals in noise in two ways: over frequency with a CFAR detector, and over time with an energy detector. The occupancy plot shows how often each frequency was in use.

### Adaptive Filtering
Removes interference. With a second sensor the filter learns the noise. With one sensor only it can remove what is predictable, such as a tone.

### Communication Receiver
A complete receiver that gets nothing but the samples, the frame format and the known preamble. The four constellations show the signal after each step.

## Performance Laboratory

A laboratory shows one signal. A **study** measures many: it repeats an experiment with new random numbers until the result is reliable.

| Study | Question |
|---|---|
| BER, ideal receiver | How many bits are wrong at a given energy per bit, compared with the exact formula? |
| BER, full receiver | What is lost when the receiver must find frequency, timing and channel by itself? |
| Detector ROC | How many signals are found for a given rate of false alarms? |
| Adaptive learning | How fast and how exactly does an adaptive filter learn? |
| Modulation classifier | How often is the modulation recognised, on signals the classifier has never seen? |

- A study holds up to four **cases**. *Add* copies the selected case; then change what you want to compare.
- Settings under *All cases* apply to every case, so the comparison stays fair.
- Vertical bars are 95 % confidence intervals. A triangle pointing down marks a point without any error: the true rate lies below it with 95 % confidence.
- Points with few errors have long bars. Raise *Bit errors* or the limit below it to shorten them.
- A study runs on while you use other workspaces. A green dot next to *Performance Laboratory* shows that it is running.

## Experiments

*Save* stores settings, seed, results, computing time and the versions of the software in one file. In **Experiments** you can

- look at the results again and write notes,
- *Open* an experiment in its laboratory and continue from there,
- mark several experiments of the same kind to compare up to four of their cases,
- export a **PDF report** with method, assumptions, settings, results, comparison and limits,
- export the numbers as **CSV** or everything as **JSON**, and import such a JSON file on another computer.

*Delete* moves the file to the folder *Deleted* inside the data folder. SPECTRA never erases it. You can empty that folder yourself.

## Files

The data folder is `Documents\SPECTRA`. Settings shows it and opens it. Experiments are readable JSON files in the folder *Experiments*. Copy the data folder to make a backup.

## When something goes wrong

| What you see | What to do |
|---|---|
| *Engine starting* for a long time | Wait. The first start after an installation can take one to two minutes, probably because the virus scanner reads every new file. Later starts take a few seconds. |
| *Engine offline* in the top bar | Press *Restart engine*. Settings on the screen are kept. |
| A signal is refused as too long | Shorten it, or raise *Largest signal* in Settings |
| A study is slow | Allow more worker processes in Settings, or lower the number of errors or trials |
| The computer is short of memory | Lower the number of worker processes in Settings |
| Results look wrong | Run the self-check in Settings. It compares three calculations with known answers. |
