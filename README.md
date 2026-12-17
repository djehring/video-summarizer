# Video Summarizer Tool

Extract transcripts from YouTube videos and generate summaries with annotated references.

## Features

- 📝 Extracts subtitles/captions from YouTube videos
- 🔍 Automatically identifies and categorizes references:
  - Studies & Papers
  - People mentioned (researchers, experts)
  - Books
  - Organizations
  - Scientific terms & concepts
  - URLs from video description
- 📄 Generates a Markdown summary document
- 🤖 Includes a ready-to-use LLM prompt for detailed summarization

## Requirements

- Python 3.11+
- yt-dlp (`brew install yt-dlp`)
- Node.js 20+ (for web interface)
- Docker (optional)

## Web Interface

### Using Docker (Recommended)
```bash
docker-compose up --build
```
Then open http://localhost:3008

### Local Development
```bash
# Terminal 1 - Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload

# Terminal 2 - Frontend
cd frontend
npm install
npm run dev
```
Then open http://localhost:5173

### YouTube transcript requests

The web app fetches captions directly by default. If YouTube blocks your host,
set `WEBSHARE_USERNAME` and `WEBSHARE_PASSWORD` in `backend/.env` or the backend
service environment. Webshare takes precedence over a generic `PROXY_URL`.

The backend tries the UK Webshare pool twice, then the general pool twice if
YouTube blocks the request or the connection fails. Set `WEBSHARE_COUNTRY` to
another two-letter country code to change the preferred pool, or leave it empty
to use the general pool throughout. A location already specified in the
Webshare username takes precedence. Direct and generic proxy connections get
one retry. Missing captions are reported immediately.

## CLI Usage

### Quick command:
```bash
./summarize "https://www.youtube.com/watch?v=VIDEO_ID"
```

### Python script:
```bash
python3 summarize_video.py "https://www.youtube.com/watch?v=VIDEO_ID"

# With custom output file:
python3 summarize_video.py "https://www.youtube.com/watch?v=VIDEO_ID" --output my_summary.md
```

### As a Python module:
```python
from summarize_video import VideoSummarizer

summarizer = VideoSummarizer()
output_path = summarizer.process_video("https://www.youtube.com/watch?v=VIDEO_ID")
```

## Output

The tool generates:

1. **`<video_title>.md`** - Main summary document with:
   - Video metadata (title, channel, duration, URL)
   - Extracted references by category
   - Full transcript (collapsible)
   - Ready-to-use LLM prompt for further summarization

2. **`<video_id>_transcript.txt`** - Raw cleaned transcript

## Example

```bash
./summarize "https://www.youtube.com/watch?v=QnloZ45PVxQ"
```

Output:
```
🎬 Processing video: https://www.youtube.com/watch?v=QnloZ45PVxQ

📹 Fetching video metadata...
📝 Downloading subtitles...
✅ Video: Why Vigorous Exercise Is 4–10x More Effective Than Moderate
✅ Channel: FoundMyFitness  
✅ Duration: 2h 10m

📄 Parsing transcript...
✅ Extracted 149,647 characters (27,235 words)

🔍 Extracting references...
✅ Found 46 references across 6 categories

📝 Generating summary document...
✅ Summary saved to: ./Why Vigorous Exercise Is 410x More Effective Than .md
```

## Reference Categories

| Category | Examples |
|----------|----------|
| Studies & Papers | Nature Communications, UK Biobank, JAMA |
| People | Dr. Ben Lavine, Dr. Rhonda Patrick |
| Books | V̇O₂ Max Essentials |
| Organizations | WHO, NIH, FDA |
| Scientific Terms | V̇O₂ max, HIIT, Zone 2, Norwegian 4x4 |
| URLs | Links from video description |

## Tips

1. **For best results**, videos should have English captions/subtitles
2. **Auto-generated captions** work but may have transcription errors
3. **Use the LLM prompt** at the end of the summary to get Claude to generate a detailed analysis
4. **The tool works offline** after downloading subtitles - great for batch processing

## Workflow

1. Run the summarizer on an interesting video
2. Open the generated Markdown file
3. Review the extracted references
4. Copy the LLM prompt into Claude for a detailed summary
5. Ask follow-up questions about specific topics

---

Created for quick research and learning from video content.
