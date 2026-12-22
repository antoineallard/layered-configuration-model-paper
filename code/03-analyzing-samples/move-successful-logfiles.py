import subprocess
from pathlib import Path

def move_completed_files():
    source_dir = "logfiles"
    target_dir = "logfiles/completed"
    search_text = "Task finished with exit code 0"

    # Create target directory if needed
    Path(target_dir).mkdir(parents=True, exist_ok=True)
    print(f"Target directory '{target_dir}' ready\n")

    moved_count = 0
    checked_count = 0

    # Get all txt files in the logfiles directory
    for txt_file in Path(source_dir).glob("*.txt"):
        # Skip if it's a directory
        if not txt_file.is_file():
            continue

        checked_count += 1
        print(f"Checking: {txt_file}")
        try:
            # Read file content
            with open(txt_file, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
                print(f"  File size: {len(content)} characters")
                if search_text in content:
                    print(f"  ✓ Found search text!")
                    # Move
                    result = subprocess.run(
                        ['mv', str(txt_file), target_dir],
                        capture_output=True,
                        text=True,
                        check=True
                    )
                    print(f"  ✓ Moved: {txt_file}")
                    if result.stdout:
                        print(f"    Output: {result.stdout.strip()}")
                    if result.stderr:
                        print(f"    Stderr: {result.stderr.strip()}")
                    moved_count += 1
                else:
                    print(f"  ✗ Search text not found")
        except subprocess.CalledProcessError as e:
            print(f"  ✗ Error moving {txt_file}")
            if e.stdout:
                print(f"    Output: {e.stdout.strip()}")
            if e.stderr:
                print(f"    Error: {e.stderr.strip()}")
        except Exception as e:
            print(f"  ✗ Error processing {txt_file}: {e}")

    print(f"\nFiles checked: {checked_count}")
    print(f"Files moved: {moved_count}")

if __name__ == "__main__":
    move_completed_files()
