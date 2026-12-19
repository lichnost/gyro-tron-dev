# The contract between the console and a game, plus the console's side of it.
idf_component_register(
    SRCS "tat_host.cpp" "blob_save.c"
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS "."
    REQUIRES engine wc_console audio loader esp_rom heap
)
target_compile_options(${COMPONENT_LIB} PRIVATE -O2)

# The project build softens the IDF defaults (-Wall -Wextra -Werror) so vendor code
# warns instead of failing; ours is warning-clean, and the softened ones are errors
# again here. Fix the cause, never silence.
target_compile_options(${COMPONENT_LIB} PRIVATE
    -Werror=unused-function -Werror=unused-variable -Werror=unused-but-set-variable
    -Werror=deprecated-declarations -Werror=extra)
