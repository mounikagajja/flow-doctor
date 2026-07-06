# from inside the flow-doctor repo root, after creating folders in Step 2

# Move the three files below into place:
# - README.md          -> repo root
# - .gitignore          -> repo root
# - architecture.md     -> docs/architecture.md

# Add placeholder files so empty folders get tracked by git
touch backend/app/api/.gitkeep backend/app/models/.gitkeep backend/app/services/.gitkeep backend/app/db/.gitkeep backend/tests/.gitkeep frontend/.gitkeep k8s/.gitkeep .github/workflows/.gitkeep

git add .
git commit -m "Phase 0: repo scaffolding and folder structure"
git push origin main