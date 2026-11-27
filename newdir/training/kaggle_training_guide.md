# 🚀 Kaggle Background Training Guide

Kaggle allows you to train your AI on a massive NVIDIA GPU in the background. If your internet drops or you turn off your PC, the Kaggle server will keep running for up to 12 hours!

I have packaged the fully updated project (including the missing SPX and DXY datasets) into this new zip file:
**`C:\Users\NUKE\Desktop\newdir\tradingbot_kaggle.zip`**

Follow these exact steps to start your background training:

### Step 1: Create a Kaggle Notebook
1. Go to [Kaggle.com](https://www.kaggle.com/) and create a free account (or log in with Google).
2. On the left sidebar, click **Create** > **New Notebook**.
3. Name your notebook something like "Gold AI Training" at the top left.

### Step 2: Upload the Zip File as a Dataset
Kaggle handles files slightly differently than Colab. We upload files as "Datasets" which are incredibly fast.
1. On the right-side panel, look for the **Input** section.
2. Click the **Add Input** button (or the `+` sign).
3. Select **Upload a Dataset** (the cloud icon at the top).
4. Give it a title (e.g., `tradingbot-data`).
5. Click **Browse Files** and select your `tradingbot_kaggle.zip` file.
6. Click **Create** and wait for it to upload (it will automatically unzip for you!).

### Step 3: Enable the GPU
> [!IMPORTANT]
> If you don't do this, it will run on a CPU and take 20 days!
1. On the right-side panel under **Notebook options**, look for **Accelerator**.
2. Change it from "None" to **GPU P100** or **GPU T4x2**.
3. It will ask to restart the session, click **Turn on GPU**.

### Step 4: Write the Training Code
Your uploaded dataset will appear in the `Input` folder (usually under `/kaggle/input/tradingbot-data/tradingbot`).
In the first code cell of your notebook, copy and paste this exact code:

```python
import os

# 1. Kaggle datasets are read-only, so we copy the folder to the working directory where we can write checkpoints!
!cp -r /kaggle/input/tradingbot-data/tradingbot /kaggle/working/tradingbot

# 2. Change into our working folder
os.chdir('/kaggle/working/tradingbot')

# 3. Start the training!
!python train/train_ultimate_150.py --steps 1000000 --device cuda --batch-size 128
```

### Step 5: Background Execution (The Magic Trick!)
Instead of clicking the "Play" button (which requires your browser to stay open), we will commit the notebook to the background.
1. At the very top right of the screen, click the **Save Version** button.
2. Under "Version Type", make sure **Save & Run All (Commit)** is selected.
3. Click **Save**.

### You are done! 🎉
You can now completely close your browser window, turn off your Wi-Fi, or shut down your PC. Kaggle has taken over and is training your AI on their servers.

To check your progress later:
1. Go to your Kaggle Profile > Notebooks.
2. Click on your notebook.
3. You will see a "Logs" or "Output" section where you can watch the training bar.
4. Once it finishes, go to the **Data / Output** tab on that page, navigate to `tradingbot/train/dreamer_ultimate/`, and download your `ppo_xauusd_latest.zip` model!
