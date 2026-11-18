SOURCE_DIR="src"
PATHS=("/lib")
FILES=("/main.py" "/boot.py")
BUILD_DIR="dist"

compile_file() {
    echo $1
    local rel_path="${1#$SOURCE_DIR/}"
    local dest_file="$BUILD_DIR/${rel_path%.py}.mpy"
    mkdir -p "$(dirname "$dest_file")"
    mpy-cross -march=rv32imc -O3 "$1" -o "$dest_file"
}
mkdir -p "$BUILD_DIR"

for p in ${PATHS[@]}; do
    find "$SOURCE_DIR$p" -type f -name "*.py" | while read -r src_file; do
        compile_file $src_file
    done
done

for f in ${FILES[@]}; do
    compile_file "$SOURCE_DIR$f"
done