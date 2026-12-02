YOUR BRAND ON EVERY CLIP
========================

Put up to two files in this folder. ClipKaro adds them to every clip it edits from then on.

logo.png     Your logo. It goes right in the bottom-right corner (no gap), small and 70% visible
             (a little see-through), for the whole clip.
             - A PNG with a see-through background looks best (JPG and WebP work too). A logo on a
               plain square (black, white, one colour) gets that background removed by itself, so
               only the logo shows; "logo_background": "keep" in settings.json leaves it as it is.
             - A logo that is a picture with its own background (a square channel picture, a photo:
               its background reaches all four corners) is made ROUND, a wide one a pill. A logo with a
               shape of its own (a see-through PNG, or one on a plain square that ClipKaro removes)
               keeps its shape. The file type doesn't matter. "logo_shape": "square" in settings.json
               leaves every logo as it is.
             - Any size: ClipKaro makes it about 120 px tall (up to 220 px wide for a wide logo).

outro.mp4    Your outro: a short video added after the end of every clip.
             - Standing, 9:16 (1080 x 1920 is best). Other shapes are fitted over a blurred copy.
             - 3 to 5 seconds is ideal. Longer than 5 s: ClipKaro warns you. Longer than 10 s:
               it is left out, so an outro is never longer than the clip itself.
             - Its sound is evened out to the clip's volume. MOV, MKV and WebM work too.

There is no intro on purpose: a clip must open on its hook.

Another corner? In settings.json, "logo_corner" and "credit_corner" can each be "top-left",
"top-right", "bottom-left" or "bottom-right" (normally the logo bottom right, the credit bottom left).

Turning them off
- For one video, tell Claude "no logo" or "no outro".
- For good, take the file out of this folder, or set "logo": false / "outro": false in settings.json.

The "(c) Channel name" credit in the bottom-left corner is separate: it is added by itself to clips
made from a YouTube link (never to your own video files). Turn it off with "source_credit": false in
settings.json, or say "no credit" for one video.

MORE THAN ONE BRAND (several channels)
======================================

Make one folder per brand inside this folder. The folder's name is the brand's name. Each brand has
its own files:

brand/mychannel/logo.png      that brand's logo (same rules as above)
brand/mychannel/outro.mp4     its outro (optional)
brand/mychannel/credit.txt    one line: its own credit text, for example  @my.channel

Pick the brand in your message: "Brand: mychannel". ("My Channel" and "my-channel" are read as the
same name.) Then:
- that brand's logo and outro are used, and only that brand's;
- its credit text takes the place of "(c) Channel name", on clips from a link and from your own files.
  Without a credit.txt the "(c) Channel name" credit stays as usual.
- "no logo", "no credit" and "no outro" still work.
- The video remembers its brand, so a clip you fix later keeps it. "Brand: none" takes it off again.

If you name a brand that isn't here, or one that has no logo yet, ClipKaro stops before it makes
anything and tells you which folder the logo goes in. It never uses another brand's logo instead.

With no brand named, the files right in this folder (logo.png, outro.mp4) are used, as above. With
none there, nothing is added.

See your brands and what each has:      python run.py brands
Check one before a long job:            python run.py brands mychannel
Live clips get the brand you name in your settings: "live_brand": "mychannel".

The files you put here are yours: they are never uploaded or committed to GitHub. That includes the
brand folders, their logos and their credit texts.
