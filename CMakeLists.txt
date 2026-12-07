cmake_minimum_required(VERSION 3.16.3...3.19.7 FATAL_ERROR)

project(MPRDragScroll)

set(EXTENSION_HOMEPAGE "https://github.com/mfl1227/SlicerMPRDragScroll#readme")
set(EXTENSION_CATEGORY "Utilities")
set(EXTENSION_CONTRIBUTORS "OpenAI / ChatGPT")
set(EXTENSION_DESCRIPTION "Browse axial, coronal, sagittal and other Slicer slice views by holding the plain left mouse button and dragging vertically.")
set(EXTENSION_ICONURL "https://raw.githubusercontent.com/mfl1227/SlicerMPRDragScroll/main/MPRDragScroll/Resources/Icons/MPRDragScroll.png")
set(EXTENSION_SCREENSHOTURLS "https://raw.githubusercontent.com/mfl1227/SlicerMPRDragScroll/main/Screenshots/MPRDragScroll.png")
set(EXTENSION_DEPENDS "NA")

find_package(Slicer REQUIRED)
include(${Slicer_USE_FILE})

add_subdirectory(MPRDragScroll)

include(${Slicer_EXTENSION_GENERATE_CONFIG})
include(${Slicer_EXTENSION_CPACK})
