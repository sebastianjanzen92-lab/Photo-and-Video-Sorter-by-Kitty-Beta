# Auto-Tagging

## Overview

PhotoSort AI can automatically classify images using CLIP zero-shot inference. Each image is compared against 50+ predefined tag prompts, and matching tags are stored in the database.

## Tag Categories

| Category | Tags |
|----------|------|
| **Scenes** | outdoor, indoor, landscape, cityscape, beach, forest, mountain, sunset, night, snow |
| **People** | people, portrait, group, children, selfie |
| **Animals** | animals, dog, cat, bird, horse, wildlife |
| **Events** | party, wedding, birthday, concert, sports, travel, holiday |
| **Food** | food, cooking, restaurant, drinks |
| **Objects** | car, architecture, flowers, art, technology, books |

Each tag uses multiple CLIP prompts (e.g. "a photo of {}" + "a picture showing {}") which are averaged for more robust classification.

## XMP Sidecar Output

Tags can be exported as XMP sidecar files (`.xmp`) alongside the original images. These are compatible with Adobe Lightroom, Bridge, and other DAM tools.

## Storage

Tags are stored in the `auto_tags` column of the project database as JSON arrays.
