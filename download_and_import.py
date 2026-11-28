import os
import sys
import subprocess
from pathlib import Path
from pyrekordbox.masterdb import MasterDatabase

def is_rekordbox_running():
    res = subprocess.run(["pgrep", "-xi", "rekordbox"], capture_output=True)
    return res.returncode == 0

def download_and_import(playlist_url, custom_name=None):
    if is_rekordbox_running():
        print("⚠️  Rekordbox is currently running!")
        print("Please close Rekordbox so the database can be updated, then press Enter to continue...")
        input()
        if is_rekordbox_running():
            print("Rekordbox is still running. Aborting to avoid database lock conflicts.")
            return

    # Determine playlist name using yt-dlp metadata
    print("Fetching playlist info from SoundCloud...")
    name_cmd = [
        "yt-dlp",
        "--print", "%(playlist_title,playlist)s",
        "--playlist-items", "1",
        playlist_url
    ]
    name_res = subprocess.run(name_cmd, capture_output=True, text=True)
    detected_name = name_res.stdout.strip()
    
    playlist_name = custom_name or (detected_name if detected_name and detected_name != "NA" else "SoundCloud Playlist")
    print(f"Playlist Name: {playlist_name}")

    music_base = Path.home() / "Documents/Music"
    output_dir = music_base / playlist_name
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n[1/3] Downloading playlist to: {output_dir}")
    output_tmpl = str(output_dir / "%(title)s.%(ext)s")
    dl_cmd = [
        "yt-dlp",
        "--extract-audio",
        "--audio-format", "mp3",
        "--ignore-errors",
        "-o", output_tmpl,
        playlist_url
    ]
    subprocess.run(dl_cmd)

    # Collect downloaded files
    audio_extensions = {".mp3", ".wav", ".aif", ".aiff", ".flac", ".m4a"}
    files = sorted([f for f in output_dir.iterdir() if f.suffix.lower() in audio_extensions])
    
    if not files:
        print("❌ No audio files found to import.")
        return

    print(f"\n[2/3] Registering {len(files)} tracks into Rekordbox master.db...")
    db = MasterDatabase()
    
    existing_playlist = db.get_playlist(Name=playlist_name).first()
    if existing_playlist:
        playlist = existing_playlist
        print(f"Using existing Rekordbox playlist '{playlist_name}' (ID: {playlist.ID})")
    else:
        playlist = db.create_playlist(name=playlist_name)
        print(f"Created new Rekordbox playlist '{playlist_name}' (ID: {playlist.ID})")

    existing_songs = [s.ContentID for s in db.get_playlist_songs(PlaylistID=playlist.ID).all()]

    for audio_file in files:
        file_path_str = str(audio_file.resolve())
        content = db.get_content(FolderPath=file_path_str).first()
        if not content:
            content = db.get_content(FileNameL=audio_file.name).first()
            
        if not content:
            content = db.add_content(audio_file.resolve())
            content.Title = audio_file.stem
            print(f"+ Added to collection: {audio_file.name}")
        else:
            if not content.Title:
                content.Title = audio_file.stem
                
        if content.ID not in existing_songs:
            db.add_to_playlist(playlist=playlist, content=content)
            print(f"+ Added to playlist '{playlist_name}': {content.Title}")

    db.commit()
    db.close()
    print("✅ Database updated successfully!")

    print("\n[3/3] Opening Rekordbox...")
    subprocess.run(["open", "-a", "rekordbox"])
    print("All done!")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: uv run --with pyrekordbox python3 download_and_import.py <SOUNDCLOUD_PLAYLIST_URL> [OPTIONAL_PLAYLIST_NAME]")
        sys.exit(1)

    url = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else None
    download_and_import(url, name)