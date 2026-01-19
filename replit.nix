{ pkgs }: {
  deps = [
    pkgs.python310
    pkgs.ffmpeg
    pkgs.redis
    pkgs.pkg-config
    pkgs.libsndfile
  ];
}
