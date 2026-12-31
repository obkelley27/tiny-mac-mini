# tiny-mac-mini

Keeps a small Mac, such as a Mac mini with 8 GB of memory, usable while it runs a local AI model.

It answers three questions: how is this Mac doing, will this model fit, and which logs have grown too long?

## What you need

A Mac and Python 3.9 or newer. Nothing to install, no internet, no password.

## How is this Mac doing?

```sh
python3 tinymac.py status
```

An example of what it can say:

```
Memory  0.6 of 8 GB can be used right now
Swap    4.6 GB
Disk    7 of 228 GB free
Biggest programs:
    3.1 GB  model-server
    0.7 GB  Browser
Memory is nearly full. Close something before you load a model.
A lot of memory is parked on the disk (swap). Answers will be slow until you close programs or restart.
The disk is getting full. macOS needs free disk space for swap; when it runs out, programs are stopped.
```

## Will this model fit?

```sh
python3 tinymac.py fits path/to/model-folder
```

It adds up the weight files (`.safetensors`, `.gguf`, `.bin`, `.npz`), adds room for the conversation and leaves room for macOS. The answer is FITS, TIGHT or TOO BIG. Use `--context 3` to keep 3 GB for long conversations.

By this rule an 8 GB Mac has about 5 GB for a model and its conversation, so the comfortable size is a model file of up to about 2.7 GB.

## Which logs are too long?

```sh
python3 tinymac.py trim path/to/logs
python3 tinymac.py trim path/to/logs --yes
```

The first command only tells you. The second cuts every `.log`, `.err` and `.out` file over 20 MB down to its newest 5 MB. The cut lines can't be brought back. Change the numbers with `--over` and `--keep`.

## What we learned on 8 GB

- **One model at a time.** Two models loaded by accident at the same moment filled the disk with swap until less than 1 GB was free.
- **"It loads" is not "it runs".** One model loaded fine and was stopped by macOS after two answers. Try several answers before you trust it.
- **Keep the disk free too.** On a small Mac, disk space is the reserve for memory.
- **Logs never stop growing by themselves.** One of ours had reached 131 MB.

## Limits

- `fits` is a rule of thumb, not a measurement. It can be wrong for unusual models.
- The memory of a program is what macOS reports for it; memory on the graphics side may not be counted.
- `trim` is made for programs that add lines to the end of their log. While a file is being cut, a line written at that same moment can be lost.

## Tests

```sh
python3 test_tinymac.py
```
