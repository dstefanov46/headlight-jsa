# Frozen HeadLight v2 image inputs

`source-1c1d8ea3fe6d.tar.gz` contains exactly the 66 files hashed in the
retained seed-101 source provenance. It is a Docker build context capsule,
not a container image. Its checksum and recovery method are recorded in
`source-capsule.json`.

Six files were recovered from the provenance's base Git commit; the other
60 were taken from individually verified checkout bytes, including the
historical dirty v2 changes. The helper checks every file against the
retained provenance before staging an isolated build context. It never
reverts files in the current checkout or copies untracked working files.

The original Dockerfile is preserved, including its pinned Python packages.
Its base-image tag and apt dependencies were not historically digest locked.
A rebuild records its actual Docker image ID, layers and retained image
identity separately; source equivalence does not establish historical image
or VM equivalence. The frozen model checkpoint is versioned separately in
`results/headlight-v2-live/bundle-full-seed-601/` and verified before building.
