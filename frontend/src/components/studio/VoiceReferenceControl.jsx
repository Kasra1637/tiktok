import { useEffect, useRef, useState } from "react";
import { AudioLines, Trash2, Upload } from "lucide-react";
import { Button } from "../ui/button";
import { GroupLabel } from "../SectionCard";
import { api, getErrorMessage } from "../../lib/api";

/**
 * Voice reference (Kasra's order, Dec 22 2026): one audio clip
 * of the presenter's voice, seated in the character setup beside
 * the cloned voice, because the reference is a property of the
 * character exactly the way the photo is — given once, then
 * standing behind every talking video until it is replaced or
 * removed.
 *
 * The route is direct, and the seat says so by its shape. The
 * founder uploads a clip; the upload alone is the save — no
 * clone is made from it, nothing is staged, and no second
 * service stands behind the seat. A talking render carries the
 * clip itself to the video model as its audio reference, so the
 * presenter speaks in that voice; the silent pick never carries
 * it, and a render the founder gave to the saved clone ("My
 * voice") is the overlay road's, not this one's. Replace stands
 * a new clip in the old one's place whole; Delete removes it.
 */
export default function VoiceReferenceControl({ profileId, busy = false }) {
  const [state, setState] = useState(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef(null);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    api
      .getProfileVoiceReference(profileId)
      .then((data) => {
        if (live) setState(data);
      })
      .catch((err) => {
        if (live) setError(getErrorMessage(err));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [profileId]);

  const uploadClip = async (file) => {
    if (!file) return;
    setWorking(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const data = await api.uploadProfileVoiceReference(profileId, form);
      setState(data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
    }
  };

  const deleteReference = async () => {
    setWorking(true);
    setError("");
    try {
      const data = await api.deleteProfileVoiceReference(profileId);
      setState(data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
    }
  };

  const disabled = busy || working;
  const reference = state?.reference || null;

  return (
    <div className="space-y-3" data-testid="profile-voice-reference">
      <GroupLabel icon={AudioLines} className="pick-head">Voice reference</GroupLabel>
      {loading ? (
        <p className="text-sm text-muted-foreground">Loading your voice reference…</p>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">
            Upload a short clip of the presenter's voice. Talking videos send
            the clip to the video model with the render, so the presenter
            speaks in that voice.
          </p>
          {reference && (
            <div className="space-y-2">
              <p className="text-sm" data-testid="profile-voice-reference-saved">
                Your voice reference is saved
                {reference.at
                  ? ` — added ${new Date(reference.at).toLocaleDateString()}.`
                  : "."}
              </p>
              {reference.media_url && (
                <audio
                  controls
                  src={reference.media_url}
                  data-testid="profile-voice-reference-player"
                  className="w-full"
                />
              )}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={disabled}
              busy={working}
              onClick={() => fileRef.current?.click()}
              data-testid="profile-voice-reference-upload"
            >
              <Upload className="h-3.5 w-3.5" />{" "}
              {reference ? "Replace the clip" : "Upload a voice clip"}
            </Button>
            {reference && (
              <Button
                variant="secondary"
                size="sm"
                disabled={disabled}
                busy={working}
                onClick={deleteReference}
                data-testid="profile-voice-reference-delete"
              >
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </Button>
            )}
            <input
              ref={fileRef}
              type="file"
              className="hidden"
              accept="audio/*,.mp3,.m4a,.wav,.webm,.ogg"
              aria-label="Voice reference file"
              onChange={(event) => {
                uploadClip(event.target.files?.[0] || null);
                event.target.value = "";
              }}
            />
          </div>
        </>
      )}
      {error && (
        <p className="text-sm text-destructive-text" role="alert" data-testid="profile-voice-reference-error">
          {error}
        </p>
      )}
    </div>
  );
}
