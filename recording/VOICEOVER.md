# VAAYA • Recording script

**Picture lock 02:53** · 1080p · 25 fps · No audio

Read only the quoted lines. Begin on the time cues and leave a little air at the end of each shot. Use one voice throughout, or switch speakers at 01:30. Say the product name consistently throughout the take.

## Speaker 1 • Discover and contribute

**00:00–00:09 | Homepage**

> What if a trip could leave a place a little better than you found it? Welcome to VAAYA.

**00:09–00:21 | Gulmarg, Kaziranga, Rann of Kutch**

> From the mountains of Gulmarg to the forests of Kaziranga and the salt flats of Kutch, every destination has its own story.

**00:21–00:30 | Search**

> Let’s plan a day in Goa. Search for Baga, and the guide brings the beach into focus.

**00:30–00:38 | Goa**

> I’ll save Goa for later. We’re using a local demo with simulated community activity.

**00:38–00:46 | Weather**

> Before heading out, I can check where the forecast applies and when it was fetched.

**00:46–00:55 | Area directory**

> I’ll narrow the guide to the North Beach Belt. Here I can explore places and look for community missions.

**00:55–01:08 | Reels**

> Reels give me a feel for the coast. I can save a favourite, share it with a friend, or open the guide to explore the area.

**01:08–01:22 | Submit a report**

> Now I’d like to contribute. I’ve picked the area, added a note about a beach walk, and attached a short clip. I confirm permission to share it and send it for review.

**01:22–01:30 | Reviewer**

> The submission stays private until a reviewer checks it and approves it for the feed.

## Speaker 2 • Join and verify

**01:30–01:36 | Community feed**

> Here’s that same contribution, now visible to other travellers.

**01:36–01:48 | Mission board**

> Let’s take the next step. The Baga beach circle is recruiting. I can read the safety instructions, acknowledge them, and confirm my place on the roster.

**01:48–02:00 | Steward workspace**

> To see how verification works, let’s open a separate, completed practice mission. The steward can review two check-ins and five evidence records from before, during and after the activity.

**02:00–02:10 | Batch and handover**

> A unique label connects the collection batch to its scan and handover. An independent reviewer checks the evidence before rewards are issued.

**02:10–02:20 | Wallet**

> That practice mission earned ten Impact Points and twenty-five experience points. The wallet shows the credit alongside the badges it unlocked.

**02:20–02:28 | Destination impact**

> Goa’s dashboard counts reviewed handovers. With no weight recorded, it makes no claim about kilograms collected.

**02:28–02:34 | My Trips**

> Back to my trip. I’ll add two stops in Goa.

**02:34–02:45 | Trip Impact**

> Let’s simulate a source change. VAAYA shows which stop is affected and suggests another option in Goa. I can swap it in and keep the other stop.

**02:45–02:53 | Closing**

> VAAYA. Living destinations. Connected communities. Discover together, experience locally, and leave a positive impact.

## Recording and export

1. Import `output/redesign/VAAYA-voiceover-ready.mp4` into the editor at 00:00. Keep the video at its original speed.
2. Record in a quiet room, about a handspan from the microphone. Use 48 kHz WAV if available. Aim for clear speech with peaks around −6 dB. Record each cue separately if you need more control.
3. Align the first voice at 00:00 and the second at 01:30. Keep the local demo banner visible. Listen once on headphones and once on a phone.
4. Export H.264 at 1920 × 1080, 25 fps, with AAC audio. To combine a single aligned narration file from the repository root instead, use the following command.

```powershell
ffmpeg -i recording/output/redesign/VAAYA-voiceover-ready.mp4 -i narration.wav -map 0:v -map 1:a -c:v copy -af apad -shortest -c:a aac -b:a 192k VAAYA-final.mp4
```
