# Canal replay preflight

The main branch and selected baseline both pointed to `014b807db48edc44a2ca0d9bd2653585bbac8182` before authoring. The study replay and its bearing-patch fork rebuilt through `edge_turn_replay.py` and `paint.py render`. The wider patch has a stronger bearing cue and a dark cuff below it. The archived blinded reviewer preferred the patch at both scales. The artist's selected finish remains the earlier version for the more natural fall. The archived raking comparison shows the stiffer raised junction. [Local whole views and matched details](preflight-comparison.png) · [Archived raking view](../linen-contact/left-at-canal/bearing-comparison-rake.png) · [Archived judgment and guard receipt](../linen-contact/left-at-canal/bearing-receipt.json)

| Run | PNG SHA-256 |
| --- | --- |
| Local selected, revision 432 | `e59d4c62184328ec63c4590766f5e5f674457007bdf00fc92a5ecbca65067bcd` |
| Local bearing patch, revision 450 | `bb679cb56563029afb469ebd5c3957ab9f5906f483b88330460bc78c2cb7ffd1` |
| Archived selected | `fe4ffebb2d809c93b551e707805677bd48b997744469dc4222d10497d618b3b8` |
| Archived bearing patch, receipt | `f755cd7e1433478940b6a48b91a64bdbeb28161f5b94a37a913513afc4ec87a7` |

Independent local runs matched both local PNGs byte for byte. Comparing decoded selected images to the archived PNG found six changed pixels across 720 × 540, each differing by one RGB level. The bearing-patch archive records a full-image hash and diagnostic images, so no paired decoded full-image comparison was available for that arm. This verifies exact local repeatability and near equality for the archived selected image. The archive does not identify the cause of the small difference.

Environment was Linux 6.18.57 x86-64, Python 3.12.14, and GCC 14.2.0. Engine `277fc1f111aaf09ee2b00f0b84df6ace2f51cc75f8f5f897fc28232a16e8ad70`, kernel `3a51ef54d1cefdb4`, native library SHA-256 `0308aa4c794586d4f9114cad960b96094844807fb30c38769c939a7b983df61b`.

The blank-recorder smoke test initially failed because the 7 px point brush was below the native 8 px minimum. The one focused repair set the common point brush to 8 px. The blank support then accepted the raking observation, and the authoring pilot's reopen/export check matched appearance, paint amount and free surface. The treatment, briefs and evaluation rule stayed frozen before any author session received them.
