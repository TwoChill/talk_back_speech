# Talk Back AI

A desktop TTS (text-to-speech) app that visualizes speech as a real-time waveform. Type something, press Enter, and watch the sine wave pulse to the actual loudness rhythm of the spoken audio.

## What it does

- Converts typed text to Dutch speech via Google TTS
- Plays the audio through your speakers
- Displays a sine wave whose amplitude is driven by the real RMS envelope of the audio — the wave grows tall on loud syllables and flattens during pauses
- Asymmetric smoothing (fast attack, slow decay) makes the animation feel organic rather than mechanical

## How it works

1. `gTTS` generates an MP3 from the input text
2. `pygame.mixer.Sound` decodes the MP3 to PCM via SDL_mixer (no ffmpeg required)
3. `numpy` computes a per-frame RMS envelope (50ms windows, 25ms hop)
4. During playback, `pygame.mixer.music.get_pos()` maps elapsed time to the envelope, modulating the wave height every 30ms

## Requirements

- Python 3.8+
- See `requirements.txt`

```
pip install -r requirements.txt
```

## Run

```
python main.py
```

## Dependencies

| Package | Purpose |
|---|---|
| `PyQt5` | GUI |
| `gTTS` | Text-to-speech (Google TTS, requires internet) |
| `pygame-ce` | Audio playback + PCM extraction |
| `numpy` | RMS envelope computation |
