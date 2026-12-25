// Static product crops captured with sample records in the actual app.
// Keeping the WebP files local lets the public page show them without
// requesting an app session or loading editor code.
const PREVIEWS = {
  profile: {
    caption: "App Profile · Approved product facts",
    images: [
      {
        name: "app-profile", width: 980, height: 633,
        alt: "Threadly’s approved App Profile with sample product facts and core features.",
        mobile: { name: "app-profile-mobile", width: 522, height: 594 },
      },
    ],
  },
  templates: {
    caption: "Create Video · Tailored templates",
    images: [
      {
        name: "templates", width: 980, height: 325,
        alt: "Tailored template cards with sample fit scores and notes about the opening and development.",
        mobile: { name: "templates-mobile", width: 480, height: 325 },
      },
    ],
  },
  script: {
    caption: "Create Video · Script review",
    images: [
      {
        name: "script", width: 980, height: 663,
        alt: "An editable hook and script in Create Video.",
        mobile: { name: "script-mobile", width: 480, height: 590 },
      },
    ],
  },
  render: {
    caption: "Create Video · Hook + Story preview",
    images: [
      {
        name: "render-settings", width: 569, height: 85,
        alt: "Render settings with the selected video model and completed status.",
        kind: "companion",
        mobile: { name: "render-settings-mobile", width: 426, height: 167 },
      },
      {
        name: "render-preview", width: 408, height: 774,
        alt: "A sample presenter in HookForge’s portrait video player.",
        kind: "phone",
      },
    ],
  },
  demo: {
    caption: "Demo + CTA · Looks and framing",
    images: [
      {
        name: "editor-settings", width: 569, height: 194,
        alt: "The base clip, framing options, and add-media tools in Demo + CTA.",
        kind: "companion",
        mobile: { name: "editor-settings-mobile", width: 507, height: 479 },
      },
      {
        name: "editor-preview", width: 289, height: 498,
        alt: "The Demo + CTA preview showing a screen recording in a phone frame.",
        kind: "phone",
        mobile: { name: "editor-preview-mobile", width: 230, height: 389 },
      },
    ],
  },
  outcomes: {
    caption: "Analytics · Recorded post results",
    images: [
      {
        name: "analytics", width: 980, height: 733,
        alt: "Analytics compares two sample posts by recorded views and verdict.",
        mobile: { name: "analytics-mobile", width: 459, height: 471 },
      },
    ],
  },
};

function previewPath(name) {
  return "/feature-previews/" + name + ".webp";
}

export default function FeaturePreview({ id }) {
  const { caption, images } = PREVIEWS[id];

  return (
    <figure className="features-figure" data-testid={"features-preview-" + id}>
      <div className={images.length === 2 ? "features-media features-media-pair" : "features-media"}>
        {images.map(({ name, width, height, alt, kind, mobile }) => (
          <picture key={name} className={"features-media-" + (kind || "wide")}>
            {mobile && (
              <source
                media="(max-width: 700px)"
                srcSet={previewPath(mobile.name)}
                width={mobile.width}
                height={mobile.height}
              />
            )}
            <img
              src={previewPath(name)}
              width={width}
              height={height}
              alt={alt}
              loading={id === "profile" ? "eager" : "lazy"}
              decoding="async"
            />
          </picture>
        ))}
      </div>
      <figcaption className="text-sm text-muted-foreground">{caption}</figcaption>
    </figure>
  );
}
