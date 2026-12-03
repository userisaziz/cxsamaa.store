"""Denoise one WAV file with DeepFilterNet. Usage: python denoise.py IN.wav OUT.wav

Also: ``--check`` prints the size in bytes of the downloaded model (0 if absent),
``--download`` fetches the model, ``--delete`` removes it, so the admin app can manage it.

Runs in its own environment (numpy<2), so the API process never imports it.
Exit code 0 on success; a message on stderr and exit code 1 on failure.
"""

import sys


def _model_bytes() -> int:
    """Bytes of the downloaded DeepFilterNet3 model in this machine's cache."""
    from pathlib import Path

    from df.utils import get_cache_dir

    folder = Path(get_cache_dir()) / "DeepFilterNet3"
    checkpoints = folder / "checkpoints"
    if not checkpoints.is_dir():
        return 0
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] in ("--check", "--download", "--delete"):
        try:
            if argv[1] == "--delete":
                import shutil
                from pathlib import Path

                from df.utils import get_cache_dir

                shutil.rmtree(Path(get_cache_dir()) / "DeepFilterNet3", ignore_errors=True)
            if argv[1] == "--download":
                from df.enhance import init_df

                init_df()
            print(_model_bytes())
        except Exception as exc:  # noqa: BLE001 - reported to the caller on stderr
            print(f"denoise failed: {exc}", file=sys.stderr)
            return 1
        return 0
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
