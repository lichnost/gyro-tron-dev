idf_component_register(
    SRCS "console.cpp" "tiltcal_store.cpp" "launcher.cpp" "icons.cpp" "settings_app.cpp" "calibrate_app.cpp" "pause_menu.cpp" "power_menu.cpp" "boot_anim.cpp" "boot_splash.cpp" "banner.cpp" "update_app.cpp" "store_app.cpp" "store_index.cpp" "wifi_setup.cpp" "scroll_list.cpp" "zone_picker.cpp" "theme.cpp"
    INCLUDE_DIRS "include"
    REQUIRES engine board net storage audio lodepng json esp_system esp_app_format nvs_flash espcoredump loader tz
)
target_compile_options(${COMPONENT_LIB} PRIVATE -O2)

# The project build softens the IDF defaults (-Wall -Wextra -Werror) so vendor code
# warns instead of failing; ours is warning-clean, and the softened ones are errors
# again here. Fix the cause, never silence.
target_compile_options(${COMPONENT_LIB} PRIVATE
    -Werror=unused-function -Werror=unused-variable -Werror=unused-but-set-variable
    -Werror=deprecated-declarations -Werror=extra)
