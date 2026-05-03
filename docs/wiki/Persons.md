# Persons & Face Recognition

## How It Works

During indexing, InsightFace (`buffalo_l`) detects faces in every image and extracts 512-dimensional face embeddings. These embeddings are clustered using DBSCAN (eps=0.55, min_samples=3) to group similar faces together.

## Persons Page

The Persons tab displays a grid of face clusters. Each card shows:

- A collage of sample faces from the cluster
- The number of photos in that cluster
- A text field to assign a name

### Workflow

1. Index your reference folder (Sort page)
2. Switch to the **Persons** tab
3. Click **Refresh** to load face clusters
4. Enter names for recognized persons
5. Click **Save** — names are stored in the project database

## Face-Based Sorting

Named persons contribute to the sorting score via the face matching component (15% weight). When an unsorted photo contains a face that matches a reference cluster, it boosts the score for the corresponding folder.

## Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| DBSCAN eps | 0.55 | Maximum distance between face embeddings in a cluster |
| DBSCAN min_samples | 3 | Minimum faces needed to form a cluster |
| Face detection size | 640×640 | Input resolution for face detector |
| Face score blend | 50/50 | Centroid similarity + k-NN average |
