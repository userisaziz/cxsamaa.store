"""Denoise one WAV file with DeepFilterNet. Usage: python denoise.py IN.wav OUT.wav

Runs in its own environment (numpy<2), so the API process never imports it.
Exit code 0 on success; a message on stderr and exit code 1 on failure.
"""

import sys


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: denoise.py IN.wav OUT.wav", file=sys.stderr)
        return 2
    src, dst = argv[1], argv[2]
    try:
        from df.enhance import enhance, init_df, load_audio, save_audio

        model, df_state, _ = init_df()
        audio, _ = load_audio(src, sr=df_state.sr())
        enhanced = enhance(model, df_state, audio)
        save_audio(dst, enhanced, df_state.sr())
    except Exception as exc:  # noqa: BLE001 - reported to the caller on stderr
        print(f"denoise failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
