"""The Voice way's made voice: one speaking turn in, its audio out.

The walk can ask for a whole turn's text to be spoken by a speech
model (see ai_service.synthesize_speech) instead of the device's
built-in voice. This router is the whole surface: it takes the
turn's text, hands back the audio, and answers 502 to every
failure, because the client's standing answer to a failed turn is
the device voice — the walk never waits on this route and never
goes silent for it. The provider key never leaves the server: it
rides the same server-side configuration as every other model
call, and nothing about it reaches the browser.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

import ai_service
from auth import get_current_user_id

router = APIRouter()


class VoiceSpeechRequest(BaseModel):
    text: str


@router.post("/voice-way/speech")
async def voice_way_speech(
    payload: VoiceSpeechRequest, user_id: str = Depends(get_current_user_id)
):
    try:
        audio, media_type = await ai_service.synthesize_speech(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=502, detail="The voice service did not answer.")
    return Response(content=audio, media_type=media_type)
